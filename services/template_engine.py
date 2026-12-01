import re
from datetime import datetime
from typing import Dict, Any, List, Optional

ITEM_TYPES = {
    "journal_article": {
        "label": "บทความวารสาร (Journal Article)",
        "icon": "file-text",
        "ku_template": "{author}.  {year}.  “{title}.”  **{source}**  {volume_issue_ku}{pages_ku}.{doi_or_url_ku}"
    },
    "book": {
        "label": "หนังสือ (Book)",
        "icon": "book",
        "ku_template": "{author}.  {year}.  **{title}.**  {edition_ku}{place}: {publisher}."
    },
    "thesis": {
        "label": "วิทยานิพนธ์ (Thesis)",
        "icon": "graduation-cap",
        "ku_template": "{author}.  {year}.  **{title}.**  {degree_ku}, {university_ku}."
    },
    "website": {
        "label": "เว็บไซต์/ออนไลน์ (Website)",
        "icon": "globe",
        "ku_template": "{author}.  {year}.  **{title}** (Online).  {url}, {accessed_date_thai}."
    },
    "conference": {
        "label": "รายงานการประชุม (Conference)",
        "icon": "users",
        "ku_template": "{author}.  {year}.  “{title}.”  ใน  **{source}.**  {place}: {publisher}{pages_conf}."
    },
    "report": {
        "label": "รายงาน (Report)",
        "icon": "clipboard-list",
        "ku_template": "{author}.  {year}.  **{title}.**  {place}: {publisher}."
    },
    "newspaper": {
        "label": "หนังสือพิมพ์/นิตยสาร (Newspaper)",
        "icon": "newspaper",
        "ku_template": "{author}.  {year}.  “{title}.”  **{source}** ({accessed_date_thai}): {pages_ku}."
    }
}

PRESET_TEMPLATES = {
    "ku_thesis": {
        "name": "คู่มือ ม.เกษตรศาสตร์ (KU Thesis - ตัวตรงเข้ม/เว้นวรรค 2 เคาะ)",
        "description": "ตามระเบียบมหาวิทยาลัยเกษตรศาสตร์: ชื่อเอกสาร/วารสารตัวหนาเข้ม, บทความในเครื่องหมายคำพูด, หลังจุดเคาะ 2 เคาะ, ผู้แต่งคนแรก นามสกุล, ชื่อย่อ คนถัดไป ชื่อย่อ นามสกุล",
        "example": "ธิติยา บงกชเพชร.  2552.  “การศึกษาสภาพการจัดการเรียนการสอนวิทยาศาสตร์ของครูวิทยาศาสตร์ระดับประถมศึกษาในโรงเรียนสังกัดกรุงเทพมหานคร.”  **วารสารวิจัย มข.**  14 (4): 346-359.\nClark, J. S., M. Fulton, and J. T. Scott, Jr.  1993.  “The consistency of land values, land rents, and capitalization formulas.”  **American Journal of Agriculture Economics**  75 (1): 147-155.",
        "template": "{author}.  {year}.  “{title}.”  **{source}**  {volume_issue_ku}{pages_ku}.{doi_or_url_ku}",
        "in_text_template": "({author_short}, {year})"
    },
    "ku_book": {
        "name": "คู่มือ ม.เกษตรศาสตร์ - หนังสือ (KU Book)",
        "description": "ชื่อผู้แต่ง.  ปีที่พิมพ์.  ชื่อหนังสือ (ตัวหนา).  ครั้งที่พิมพ์.  สถานที่พิมพ์: สำนักพิมพ์.",
        "example": "ทิพวรรณ หล่อสุวรรณรัตน์.  2551.  **องค์การแห่งความรู้: จากแนวคิดสู่การปฏิบัติ.**  พิมพ์ครั้งที่ 4.  กรุงเทพมหานคร: รัตนไตร.\nGoodwin, C. J.  1995.  **Research in Psychology: Methods and Design.**  New York: John Wiley & Sons, Inc.",
        "template": "{author}.  {year}.  **{title}.**  {edition_ku}{place}: {publisher}.",
        "in_text_template": "({author_short}, {year})"
    },
    "ku_web": {
        "name": "คู่มือ ม.เกษตรศาสตร์ - เว็บไซต์/อินเทอร์เน็ต (KU Online)",
        "description": "ชื่อผู้เขียน.  ปีที่ตีพิมพ์.  ชื่อเอกสาร (Online).  ระบุ website, วัน เดือน ปี. (ที่สืบค้น)",
        "example": "บัณฑิตวิทยาลัย มหาวิทยาลัยเกษตรศาสตร์.  2551.  **การบริหารงานของบัณฑิตวิทยาลัย** (Online).  www.grad.ku.ac.th, 1 กุมภาพันธ์ 2553.",
        "template": "{author}.  {year}.  **{title}** (Online).  {url}, {accessed_date_thai}.",
        "in_text_template": "({author_short}, {year})"
    },
    "apa7": {
        "name": "APA 7th Edition",
        "description": "Author, A. A. (Year). Title of article. Title of Periodical, volume(issue), pages. https://doi.org/xx",
        "example": "Smith, J. A., & Doe, R. (2023). Exploring machine learning for reference generation. *Journal of Academic Computing*, *15*(2), 112-125. https://doi.org/10.1016/j.jac.2023.01.002",
        "template": "{author_apa}. ({year}). {title}. *{source}*, *{volume}*({issue}), {pages}. {doi_or_url}",
        "in_text_template": "({author_short}, {year})"
    },
    "ieee": {
        "name": "IEEE (Numbered Style)",
        "description": "[1] A. Author, \"Title of paper,\" Abbrev. Title of Periodical, vol. x, no. x, pp. xxx-xxx, Month, year.",
        "example": "[1] J. K. Author and R. H. Co-author, \"Automated reference generation from documents,\" *IEEE Trans. Knowl. Data Eng.*, vol. 35, no. 4, pp. 120-128, Apr. 2023.",
        "template": "[{index}] {author_ieee}, \"{title},\" *{source}*, vol. {volume}, no. {issue}, pp. {pages}, {year}{doi_or_url_ieee}.",
        "in_text_template": "[{index}]"
    },
    "vancouver": {
        "name": "Vancouver (Biomedical)",
        "description": "Author(s). Title of article. Title of Journal. Year;Volume(Issue):Pages.",
        "example": "Smith JA, Doe R, Johnson C. Digital citation techniques in clinical research. Lancet Digit Health. 2022;4(5):e310-e318.",
        "template": "{author_vancouver}. {title}. {source}. {year};{volume}{issue_paren}:{pages}. {doi_or_url}",
        "in_text_template": "({index})"
    }
}

THAI_MONTHS = [
    "", "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"
]

def format_thai_authors_ku(authors: List[str]) -> str:
    if not authors:
        return "นิรนาม"
    cleaned = [a.strip() for a in authors if a.strip()]
    if not cleaned:
        return "นิรนาม"
    if len(cleaned) == 1:
        return cleaned[0]
    elif len(cleaned) == 2:
        return f"{cleaned[0]} และ {cleaned[1]}"
    elif len(cleaned) == 3:
        return f"{cleaned[0]}, {cleaned[1]}, และ {cleaned[2]}"
    else:
        return f"{cleaned[0]} และคณะ"

def format_english_authors_ku(authors: List[str]) -> str:
    if not authors:
        return "Anonymous"
    cleaned = [a.strip() for a in authors if a.strip()]
    if not cleaned:
        return "Anonymous"

    def parse_name(name_str):
        if "," in name_str:
            parts = name_str.split(",", 1)
            last = parts[0].strip()
            rest = parts[1].strip()
            initials = " ".join([f"{p[0]}." for p in rest.split() if p and p[0].isalpha()])
            return last, initials
        else:
            parts = name_str.split()
            if len(parts) >= 2:
                last = parts[-1]
                initials = " ".join([f"{p[0]}." for p in parts[:-1] if p and p[0].isalpha()])
                return last, initials
            return name_str, ""

    if len(cleaned) == 1:
        last, initials = parse_name(cleaned[0])
        return f"{last}, {initials}" if initials else last
    elif len(cleaned) == 2:
        last1, init1 = parse_name(cleaned[0])
        last2, init2 = parse_name(cleaned[1])
        first = f"{last1}, {init1}" if init1 else last1
        second = f"{init2} {last2}" if init2 else last2
        return f"{first} and {second}"
    elif len(cleaned) == 3:
        last1, init1 = parse_name(cleaned[0])
        last2, init2 = parse_name(cleaned[1])
        last3, init3 = parse_name(cleaned[2])
        first = f"{last1}, {init1}" if init1 else last1
        second = f"{init2} {last2}" if init2 else last2
        third = f"{init3} {last3}" if init3 else last3
        return f"{first}, {second}, and {third}"
    else:
        last1, init1 = parse_name(cleaned[0])
        first = f"{last1}, {init1}" if init1 else last1
        return f"{first} et al."

def render_template(
    template_str: str,
    meta: Dict[str, Any],
    index: int = 1
) -> str:
    authors_raw = meta.get("authors") or []
    if isinstance(authors_raw, str):
        authors_raw = [a.strip() for a in re.split(r'[,;]|\band\b|\bและ\b', authors_raw) if a.strip()]

    is_thai = any(re.search(r'[\u0E00-\u0E7F]', a) for a in authors_raw) or bool(re.search(r'[\u0E00-\u0E7F]', meta.get("title", "")))

    if is_thai:
        author_ku = format_thai_authors_ku(authors_raw)
        # For Thai in-text: use full name (ชื่อและนามสกุล) for 1, 2, or >=3 authors (+ และคณะ)
        first_author_full = authors_raw[0].strip() if authors_raw else "นิรนาม"
        if len(authors_raw) > 2:
            author_short = f"{first_author_full} และคณะ"
        elif len(authors_raw) == 2:
            second_author_full = authors_raw[1].strip()
            author_short = f"{first_author_full} และ {second_author_full}"
        else:
            author_short = first_author_full
    else:
        author_ku = format_english_authors_ku(authors_raw)
        author_short = authors_raw[0].split()[-1] if authors_raw else "Anonymous"
        if len(authors_raw) > 2:
            author_short += " et al."
        elif len(authors_raw) == 2:
            author_short = f"{author_short} and {authors_raw[1].split()[-1]}"

    year = str(meta.get("year") or "").strip()
    if not year:
        year = "ม.ป.ป." if is_thai else "n.d."

    title = str(meta.get("title") or "ไม่ระบุชื่อเรื่อง").strip()
    source = str(meta.get("source") or meta.get("publisher") or meta.get("site_name") or "").strip()
    volume = str(meta.get("volume") or "").strip()
    issue = str(meta.get("issue") or "").strip()
    pages = str(meta.get("pages") or "").strip()
    doi = str(meta.get("doi") or "").strip()
    url = str(meta.get("url") or "").strip()
    place = str(meta.get("place") or ("กรุงเทพมหานคร" if is_thai else "")).strip()
    publisher = str(meta.get("publisher") or source or ("สำนักพิมพ์" if is_thai else "")).strip()

    if volume and issue:
        volume_issue_ku = f"{volume} ({issue}): "
    elif volume:
        volume_issue_ku = f"{volume}: "
    elif issue:
        volume_issue_ku = f"({issue}): "
    else:
        volume_issue_ku = ""

    pages_ku = pages if pages else ""
    pages_conf = f", {pages}" if pages else ""
    doi_or_url_ku = f"  {url}" if url else (f"  https://doi.org/{doi}" if doi else "")

    now = datetime.now()
    th_year = now.year + 543
    th_month = THAI_MONTHS[now.month]
    accessed_date_thai = f"{now.day} {th_month} {th_year}"

    degree_ku = meta.get("degree") or ("วิทยานิพนธ์ศิลปศาสตรมหาบัณฑิต" if is_thai else "Master's Thesis")
    university_ku = meta.get("university") or source or ("มหาวิทยาลัยเกษตรศาสตร์" if is_thai else "Kasetsart University")

    data = {
        "index": str(index),
        "author": author_ku,
        "author_short": author_short,
        "author_apa": author_ku,
        "author_ieee": author_ku,
        "author_vancouver": ", ".join(authors_raw[:6]) + (" et al." if len(authors_raw) > 6 else ""),
        "year": year,
        "title": title,
        "source": source,
        "volume": volume,
        "issue": issue,
        "volume_issue": f", {volume}({issue})" if (volume and issue) else (f", {volume}" if volume else ""),
        "volume_issue_ku": volume_issue_ku,
        "issue_paren": f"({issue})" if issue else "",
        "pages": pages,
        "pages_ku": pages_ku,
        "pages_conf": pages_conf,
        "place": place or ("ม.ป.ท." if is_thai else "n.p."),
        "publisher": publisher,
        "edition_ku": "",
        "degree_ku": degree_ku,
        "university_ku": university_ku,
        "doi": doi,
        "url": url,
        "doi_or_url": f"https://doi.org/{doi}" if doi else (url or ""),
        "doi_or_url_ku": doi_or_url_ku,
        "doi_or_url_ieee": f", doi: {doi}" if doi else (f", [Online]. Available: {url}" if url else ""),
        "accessed_date": now.strftime("%d %B %Y"),
        "accessed_date_thai": accessed_date_thai
    }

    result = template_str
    for k, v in data.items():
        result = re.sub(rf"\{{{k}\}}", v, result)

    result = re.sub(r'\*\*\s*\*\*', '', result)
    result = re.sub(r'\*\s*\*|\*\*', '', result)
    result = re.sub(r'“\s*”|"\s*"', '', result)
    result = re.sub(r'\(\s*\)', '', result)
    result = re.sub(r':\s*\.', '.', result)
    result = re.sub(r'\.\s*\.', '.', result)
    result = re.sub(r',\s*,', ',', result)
    result = re.sub(r'\s{3,}', '  ', result).strip()
    return result

def format_citation_for_type(item_type: str, meta: Dict[str, Any]) -> str:
    """Format citation strictly according to KU thesis rules for the given item type"""
    t_info = ITEM_TYPES.get(item_type)
    if not t_info:
        t_info = ITEM_TYPES["journal_article"]
    template_str = t_info["ku_template"]
    return render_template(template_str, meta)


def enforce_thai_in_text(in_text: str, metadata: Dict[str, Any], formatted: str = "") -> str:
    """Ensure Thai in-text citations use 'และคณะ' (not 'et al.') and include full name (ชื่อและนามสกุล)."""
    if not in_text:
        return in_text
    authors = metadata.get("authors") or []
    if isinstance(authors, str):
        authors = [a.strip() for a in re.split(r'[,;]|\band\b|\bและ\b', authors) if a.strip()]

    is_thai = bool(
        re.search(r'[\u0E00-\u0E7F]', in_text)
        or re.search(r'[\u0E00-\u0E7F]', formatted)
        or re.search(r'[\u0E00-\u0E7F]', str(metadata.get("title", "")))
        or any(re.search(r'[\u0E00-\u0E7F]', str(a)) for a in authors)
    )
    if not is_thai:
        return in_text

    result = re.sub(r'\s+et\s+al\.?', ' และคณะ', in_text, flags=re.I)

    # Expand first-name-only to full name (ชื่อและนามสกุล) if metadata has full names
    for full_name in authors[:2]:
        full_name = str(full_name).strip()
        if " " in full_name:
            first_name = full_name.split()[0]
            if first_name and full_name not in result and first_name in result:
                result = result.replace(first_name, full_name, 1)

    return result
