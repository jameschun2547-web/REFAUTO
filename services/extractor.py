import io
import re
from typing import Dict, Any, Optional, List, Tuple
import fitz  # PyMuPDF
import docx
import httpx
from bs4 import BeautifulSoup

THAI_PUA_MAP = str.maketrans({
    "\uf700": "\u0e10",  # ฐ
    "\uf701": "\u0e34",  # ิ
    "\uf702": "\u0e35",  # ี
    "\uf703": "\u0e36",  # ึ
    "\uf704": "\u0e37",  # ื
    "\uf705": "\u0e48",  # ่
    "\uf706": "\u0e49",  # ้
    "\uf707": "\u0e4a",  # ๊
    "\uf708": "\u0e4b",  # ๋
    "\uf709": "\u0e4c",  # ์
    "\uf70a": "\u0e48",  # ่
    "\uf70b": "\u0e49",  # ้
    "\uf70c": "\u0e4a",  # ๊
    "\uf70d": "\u0e4b",  # ๋
    "\uf70e": "\u0e4c",  # ์
    "\uf70f": "\u0e0d",  # ญ
    "\uf710": "\u0e31",  # ั
    "\uf711": "\u0e4d",  # ํ
    "\uf712": "\u0e47",  # ็
    "\uf713": "\u0e48",  # ่
    "\uf714": "\u0e49",  # ้
    "\uf715": "\u0e4a",  # ๊
    "\uf716": "\u0e4b",  # ๋
    "\uf717": "\u0e4c",  # ์
    "\uf718": "\u0e38",  # ุ
    "\uf719": "\u0e39",  # ู
    "\uf71a": "\u0e3a",  # ฺ
})

def normalize_thai_pua(text: str) -> str:
    """Convert Thai Private Use Area (U+F700-U+F71A) and strip unrenderable PUA/control boxes."""
    if not text:
        return ""
    text = text.translate(THAI_PUA_MAP)
    # Remove any remaining Private Use Area chars (e.g. U+E000-U+F8FF, U+F0000-U+FFFFD, U+100000-U+10FFFD)
    # and replacement char U+FFFD or control chars (except \n, \r, \t)
    text = re.sub(r'[\uE000-\uF8FF\uFFFD\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    text = re.sub(r'[\U000F0000-\U0010FFFF]', '', text)
    return text

def clean_text(text: str) -> str:
    if not text:
        return ""
    text = normalize_thai_pua(text)
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()

def extract_doi(text: str) -> Optional[str]:
    match = re.search(r'10\.\d{4,9}/[-._;()/:A-Za-z0-9]+', text)
    if match:
        doi = match.group(0).rstrip('.,;()')
        return doi
    return None

def extract_page_number_from_block(text: str) -> Optional[int]:
    """Check if a text block represents a printed page number"""
    t = text.strip()
    # Direct single number: e.g. "45", "128"
    if re.fullmatch(r'\d{1,5}', t):
        val = int(t)
        if 1 <= val <= 99999:
            return val
    # Formats like "- 45 -", "[45]", "Page 45", "p. 45", "หน้า 45"
    m = re.search(r'(?:^|[^\w])(?:page|p\.|pp\.|หน้า|[-–—\[])\s*(\d{1,5})\s*(?:[-–—\]]|$)', t, re.I)
    if m:
        return int(m.group(1))
    return None

def find_page_numbers_in_pdf(doc: fitz.Document) -> Tuple[Optional[str], Optional[int], Optional[int]]:
    """
    Examines header and footer positions on the first, second, and last pages
    to accurately determine the journal article's true printed page range.
    """
    total_pages = len(doc)
    if total_pages == 0:
        return None, None, None

    # 1. Search text across first page and last page for explicit ranges like "pp. 45-58", "45-58", "Pages 12-25"
    for page_idx in [0, total_pages - 1]:
        p_text = doc[page_idx].get_text("text")
        # Look for e.g. "pp. 45-58", "pages 120-135", "Vol. 10, No. 2, 45-58"
        m_range = re.search(r'(?:pp?\.?|pages?|หน้า)\s*(\d{1,5})\s*[-–—]\s*(\d{1,5})', p_text, re.I)
        if m_range:
            p1, p2 = int(m_range.group(1)), int(m_range.group(2))
            if p2 >= p1 and (p2 - p1) < 100:  # reasonable article length
                return f"{p1}-{p2}", p1, p2

    def get_candidate_numbers_at_positions(page: fitz.Page) -> List[Tuple[str, int, float]]:
        """
        Returns list of (position_type, number, y_coord) found in headers and footers.
        Positions: top (y < 15%), bottom (y > 85%)
        """
        rect = page.rect
        h = rect.height
        blocks = page.get_text("blocks")
        found = []
        for b in blocks:
            x0, y0, x1, y1, text, bno, btype = b
            if btype != 0:
                continue
            # Header position: top 15%
            if y0 < h * 0.15:
                num = extract_page_number_from_block(text)
                if num is not None:
                    found.append(("header", num, y0))
            # Footer position: bottom 15%
            elif y1 > h * 0.85:
                num = extract_page_number_from_block(text)
                if num is not None:
                    found.append(("footer", num, y1))
        return found

    first_candidates = get_candidate_numbers_at_positions(doc[0])
    last_candidates = get_candidate_numbers_at_positions(doc[total_pages - 1])

    # If document has at least 2 pages, inspect second page to verify numbering progression
    second_candidates = get_candidate_numbers_at_positions(doc[1]) if total_pages > 1 else []

    first_num = None
    last_num = None

    # Check for position consistency (e.g. both in footer or both in header)
    for pos1, num1, _ in first_candidates:
        # Check against second page (num1 + 1)
        confirmed = False
        for pos2, num2, _ in second_candidates:
            if num2 == num1 + 1:
                confirmed = True
                first_num = num1
                break
        if confirmed:
            break

    # If first_num was not confirmed by second page, take the most plausible number
    if first_num is None and first_candidates:
        # Avoid year numbers like 2015, 2024, 2558
        filtered = [n for _, n, _ in first_candidates if not (1900 <= n <= 2600)]
        if filtered:
            first_num = filtered[0]
        elif first_candidates:
            first_num = first_candidates[0][1]

    # Look for last page number
    if last_candidates:
        filtered_last = [n for _, n, _ in last_candidates if not (1900 <= n <= 2600)]
        if first_num is not None:
            # Last page must be >= first_num
            valid_last = [n for n in filtered_last if n >= first_num and (n - first_num) <= (total_pages + 5)]
            if valid_last:
                last_num = valid_last[0]
        if last_num is None and filtered_last:
            last_num = filtered_last[0]

    # Calculate range
    if first_num is not None and last_num is not None and last_num >= first_num:
        return f"{first_num}-{last_num}", first_num, last_num
    elif first_num is not None:
        calc_last = first_num + total_pages - 1
        return f"{first_num}-{calc_last}", first_num, calc_last
    elif last_num is not None and last_num >= total_pages:
        calc_first = last_num - total_pages + 1
        return f"{calc_first}-{last_num}", calc_first, last_num

    return None, None, None

def is_garbage_title(title: str) -> bool:
    if not title:
        return True
    t = title.strip().lower()
    garbage_endings = ('.indd', '.pdf', '.docx', '.doc', '.eps', '.ai', '.cdr', '.psd', '.indd"', ".indd'")
    if any(t.endswith(ext) for ext in garbage_endings):
        return True
    # Also match if the entire string is a filename with extension
    if re.search(r'\.\w{2,5}$', t) and len(t) < 50 and ' ' not in t:
        return True
    garbage_keywords = ['untitled', 'microsoft word', 'page 1', 'document1', 'presentation', 'scan',
                        'book.indd', '.indd', 'cover', 'template', 'layout', 'placeholder']
    if any(k in t for k in garbage_keywords):
        return True
    if len(t) < 3:
        return True
    # Reject titles that are purely numeric or look like page numbers
    if re.fullmatch(r'\d+', t):
        return True
    return False

def heuristic_parse_academic_text(text: str, filename: str = "") -> Dict[str, Any]:
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    
    # 1. Detect Year
    year = ""
    match_th_year = re.search(r'\b(25[3-7]\d)\b', text)
    if match_th_year:
        year = match_th_year.group(1)
    else:
        match_en_year = re.search(r'\b(19\d\d|20[0-2]\d)\b', text)
        if match_en_year:
            year = match_en_year.group(1)

    if not year and filename:
        match_fn_year = re.search(r'\b(25[3-7]\d|19\d\d|20[0-2]\d)\b', filename)
        if match_fn_year:
            year = match_fn_year.group(1)

    # 2. Detect Volume and Issue
    volume = ""
    issue = ""
    match_vol_iss = re.search(r'(?:Vol(?:ume)?\.?|ปีที่)\s*(\d+)\s*(?:(?:No\.?|ฉบับที่|Issue)\s*(\d+))?', text, re.I)
    if match_vol_iss:
        volume = match_vol_iss.group(1) or ""
        issue = match_vol_iss.group(2) or ""

    if not volume and filename:
        match_fn_vol = re.search(r'No\.?\s*(\d+)\.?(\d+)?', filename, re.I)
        if match_fn_vol:
            volume = match_fn_vol.group(1) or ""
            issue = match_fn_vol.group(2) or ""

    # 3. Detect Journal Name (look for common patterns)
    journal_name = ""
    journal_patterns = [
        r'(วารสาร[\u0E00-\u0E7F\s]+(?:[\u0E00-\u0E7F]+\s*){0,5})',
        r'(Journal\s+of\s+[\w\s,]+(?:Engineering|Science|Technology|Research|Education|Management|Agriculture|Medicine|Health|Economics|Business|Social|Arts|Humanities)[\w\s]*)',
        r'([\w\s]+(?:Journal|Review|Bulletin|Proceedings|Transactions|Letters|Annals|Archives))',
    ]
    for jp in journal_patterns:
        m = re.search(jp, text, re.I)
        if m:
            jn = m.group(1).strip()
            if len(jn) > 5 and not is_garbage_title(jn):
                journal_name = jn
                break

    # 4. Detect Title and Authors with improved logic
    candidate_title = ""
    candidate_authors = []
    
    # Skip lines that are clearly NOT title/authors
    skip_patterns = re.compile(
        r'^(ISSN|ISBN|DOI|http|www\.|vol\.|ปีที่|ฉบับที่|---\s*PAGE|'
        r'Received|Accepted|Published|Corresponding|'
        r'[Ee]-?mail|@|Copyright|©|\d+$|^\d+\s*$|'
        r'สาขาวิชา|ภาควิชา|คณะ\w+ศาสตร์|Faculty|Department|School)',
        re.I
    )
    
    # For Thai academic papers, the title is often the longest meaningful line in the first few lines
    content_lines = []
    for line in lines[:20]:
        if len(line) < 3:
            continue
        if skip_patterns.search(line):
            continue
        if is_garbage_title(line):
            continue
        content_lines.append(line)

    if content_lines:
        # Strategy: Find the longest line in the first 5 content lines as title candidate
        # (academic paper titles tend to be the longest line at the top)
        best_title_idx = 0
        best_title_len = 0
        for i, cl in enumerate(content_lines[:5]):
            # Weight Thai lines higher (Thai titles are often the first real content)
            is_th_line = bool(re.search(r'[\u0E00-\u0E7F]', cl))
            effective_len = len(cl) * (1.2 if is_th_line else 1.0)
            if effective_len > best_title_len and len(cl) > 10:
                best_title_len = effective_len
                best_title_idx = i
        
        candidate_title = content_lines[best_title_idx]
        
        # If title is short, try combining with next line
        if len(candidate_title) < 40 and best_title_idx + 1 < len(content_lines):
            next_line = content_lines[best_title_idx + 1]
            if not re.search(r'(มหาวิทยาลัย|department|faculty|author|email|@|บทคัดย่อ|abstract)', next_line, re.I):
                candidate_title += " " + next_line

    # 5. Detect Authors - look for name patterns
    if content_lines:
        for cl in content_lines:
            if cl == candidate_title:
                continue
            if re.search(r'(บทคัดย่อ|abstract|introduction|คำนำ|keywords|คำสำคัญ)', cl, re.I):
                break
            # Skip if it looks like journal name
            if cl == journal_name:
                continue
            # Check for Thai name patterns (ชื่อ นามสกุล)
            thai_name_pattern = re.search(r'^[\u0E00-\u0E7F\s,]+$', cl)
            # Check for English name patterns
            eng_name_pattern = re.search(r'^[A-Z][a-z]+\s', cl)
            # Check for lines with * or 1 or 2 (superscript author affiliations)
            has_affiliation_markers = re.search(r'[*¹²³⁴⁵\d]', cl)
            
            if (thai_name_pattern or eng_name_pattern or has_affiliation_markers) and len(cl) < 120:
                # Clean up affiliation markers
                cleaned_author = re.sub(r'[*¹²³⁴⁵⁶⁷⁸⁹⁰\d]', '', cl).strip()
                cleaned_author = re.sub(r'\s+', ' ', cleaned_author).strip()
                if cleaned_author and len(cleaned_author) > 2 and len(cleaned_author) < 100:
                    # Split multiple authors from one line (comma or "and" separated)
                    if ',' in cleaned_author or ' and ' in cleaned_author or ' และ ' in cleaned_author:
                        parts = re.split(r',\s*|\s+and\s+|\s+และ\s+', cleaned_author)
                        for p in parts:
                            p = p.strip()
                            if p and len(p) > 2:
                                candidate_authors.append(p)
                    else:
                        candidate_authors.append(cleaned_author)
            
            # Stop after finding authors (usually just 1-2 lines of authors)
            if candidate_authors and not thai_name_pattern and not eng_name_pattern:
                break

    return {
        "title": candidate_title,
        "authors": candidate_authors,
        "year": year,
        "volume": volume,
        "issue": issue,
        "journal_name": journal_name
    }

def extract_from_pdf(file_bytes: bytes, filename: str = "") -> Dict[str, Any]:
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    meta = doc.metadata or {}
    total_pages = len(doc)
    
    # 1. Inspect first 3 pages and also the LAST page
    extracted_pages = []
    max_first = min(3, total_pages)
    for page_num in range(max_first):
        page = doc[page_num]
        extracted_pages.append(f"--- PAGE {page_num + 1} ---\n" + page.get_text("text"))
        
    # Also extract last page header and footer
    last_page_sample = ""
    if total_pages > max_first:
        last_page = doc[total_pages - 1]
        last_page_text = last_page.get_text("text")
        last_page_sample = f"\n--- LAST PAGE (PAGE {total_pages}) ---\n" + last_page_text[-1000:]
        extracted_pages.append(last_page_sample)

    full_text = normalize_thai_pua("\n".join(extracted_pages))
    doi = extract_doi(full_text) or extract_doi(str(meta))

    # 2. Extract true journal page numbers from headers/footers
    detected_pages, p_start, p_end = find_page_numbers_in_pdf(doc)

    meta_title = normalize_thai_pua(meta.get("title", "").strip())
    if is_garbage_title(meta_title):
        meta_title = ""

    meta_author = normalize_thai_pua(meta.get("author", "").strip())
    if is_garbage_title(meta_author):
        meta_author = ""

    parsed = heuristic_parse_academic_text(full_text, filename=filename)

    resolved_title = meta_title or parsed["title"] or filename.rsplit(".", 1)[0]
    resolved_authors = [meta_author] if meta_author else parsed["authors"]

    return {
        "source_type": "pdf",
        "filename": filename,
        "total_pages": total_pages,
        "text_sample": clean_text(full_text[:4000]),
        "detected_doi": doi,
        "detected_pages": detected_pages,  # e.g. "45-58"
        "heuristic": parsed,
        "raw_metadata": {
            "title": resolved_title,
            "author": ", ".join(resolved_authors) if resolved_authors else "",
            "year": parsed["year"],
            "volume": parsed["volume"],
            "issue": parsed["issue"],
            "pages": detected_pages or "",
            "journal_name": parsed.get("journal_name", ""),
            "creator": meta.get("creator", ""),
            "producer": meta.get("producer", "")
        }
    }

def extract_from_docx(file_bytes: bytes, filename: str = "") -> Dict[str, Any]:
    doc = docx.Document(io.BytesIO(file_bytes))
    core_props = doc.core_properties
    
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    sample_text = "\n".join(paragraphs[:25])
    doi = extract_doi(sample_text)

    # Search for pages in text
    detected_pages = None
    m_range = re.search(r'(?:pp?\.?|pages?|หน้า)\s*(\d{1,5})\s*[-–—]\s*(\d{1,5})', sample_text, re.I)
    if m_range:
        detected_pages = f"{m_range.group(1)}-{m_range.group(2)}"

    parsed = heuristic_parse_academic_text(sample_text, filename=filename)

    meta_title = core_props.title or ""
    if is_garbage_title(meta_title):
        meta_title = ""

    resolved_title = meta_title or parsed["title"] or filename.rsplit(".", 1)[0]
    resolved_author = core_props.author or (", ".join(parsed["authors"]) if parsed["authors"] else "")

    return {
        "source_type": "docx",
        "filename": filename,
        "total_paragraphs": len(paragraphs),
        "text_sample": clean_text(sample_text[:4000]),
        "detected_doi": doi,
        "detected_pages": detected_pages,
        "heuristic": parsed,
        "raw_metadata": {
            "title": resolved_title,
            "author": resolved_author,
            "year": parsed["year"],
            "volume": parsed["volume"],
            "issue": parsed["issue"],
            "pages": detected_pages or ""
        }
    }

async def extract_from_url(url: str) -> Dict[str, Any]:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "th-TH,th;q=0.9,en-US;q=0.8,en;q=0.7",
    }
    
    async with httpx.AsyncClient(headers=headers, timeout=15.0, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        html = resp.text

    soup = BeautifulSoup(html, "html.parser")

    citation_title = soup.find("meta", {"name": re.compile(r"^citation_title$", re.I)})
    citation_author_tags = soup.find_all("meta", {"name": re.compile(r"^citation_author$", re.I)})
    citation_authors = [tag.get("content", "").strip() for tag in citation_author_tags if tag.get("content")]
    citation_journal = soup.find("meta", {"name": re.compile(r"^citation_journal_title$", re.I)})
    citation_date = soup.find("meta", {"name": re.compile(r"^citation_publication_date$", re.I)})
    citation_volume = soup.find("meta", {"name": re.compile(r"^citation_volume$", re.I)})
    citation_issue = soup.find("meta", {"name": re.compile(r"^citation_issue$", re.I)})
    citation_firstpage = soup.find("meta", {"name": re.compile(r"^citation_firstpage$", re.I)})
    citation_lastpage = soup.find("meta", {"name": re.compile(r"^citation_lastpage$", re.I)})
    citation_doi = soup.find("meta", {"name": re.compile(r"^citation_doi$", re.I)})

    og_title = soup.find("meta", property="og:title")
    og_site = soup.find("meta", property="og:site_name")
    og_author = soup.find("meta", property=re.compile(r"author", re.I)) or soup.find("meta", {"name": re.compile(r"author", re.I)})
    og_date = (
        soup.find("meta", property="article:published_time") or 
        soup.find("meta", {"name": "pubdate"}) or
        soup.find("meta", {"name": "date"})
    )

    page_title = soup.title.string.strip() if (soup.title and soup.title.string) else ""
    
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
        
    main_text = soup.get_text(separator="\n")
    sample_text = clean_text(main_text)[:3500]
    
    detected_doi = (citation_doi.get("content") if citation_doi else None) or extract_doi(sample_text)

    resolved_title = ""
    if citation_title and citation_title.get("content"):
        resolved_title = citation_title.get("content").strip()
    elif og_title and og_title.get("content"):
        resolved_title = og_title.get("content").strip()
    else:
        resolved_title = page_title

    resolved_author = ", ".join(citation_authors) if citation_authors else (og_author.get("content", "").strip() if og_author else "")
    resolved_site = (citation_journal.get("content") if citation_journal else None) or (og_site.get("content") if og_site else "")
    resolved_date = (citation_date.get("content") if citation_date else None) or (og_date.get("content") if og_date else "")
    
    pages = ""
    if citation_firstpage and citation_lastpage:
        pages = f"{citation_firstpage.get('content')}-{citation_lastpage.get('content')}"
    elif citation_firstpage:
        pages = citation_firstpage.get('content')

    return {
        "source_type": "url",
        "url": str(resp.url),
        "text_sample": sample_text,
        "detected_doi": detected_doi,
        "detected_pages": pages or None,
        "raw_metadata": {
            "title": resolved_title,
            "author": resolved_author,
            "site_name": resolved_site,
            "published_date": resolved_date,
            "volume": citation_volume.get("content") if citation_volume else "",
            "issue": citation_issue.get("content") if citation_issue else "",
            "pages": pages,
            "citation_authors": citation_authors
        }
    }
