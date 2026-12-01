import os
import json
import re
import asyncio
import traceback
from typing import Dict, Any, Optional, List
import httpx
from services.template_engine import enforce_thai_in_text
from services.extractor import normalize_thai_pua

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

# Cache available models per API key
_CACHED_MODELS: Dict[str, List[str]] = {}

PREFERRED_FAST_MODELS = [
    "gemini-2.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.8-flash",
    "gemini-3.5-flash",
    "gemini-flash-latest"
]

EXCLUDE_KEYWORDS = ["tts", "audio", "embed", "imagen", "robotics", "realtime", "aqa", "gemma", "image", "clip", "transcribe", "argon", "carbon", "neon", "hydrogen"]

async def get_available_models(api_key: str, client: httpx.AsyncClient) -> List[str]:
    """Fetch text models and prioritize ultra-fast flash-lite models"""
    if api_key in _CACHED_MODELS and _CACHED_MODELS[api_key]:
        return _CACHED_MODELS[api_key]
        
    url = f"{GEMINI_BASE_URL}/models?key={api_key}"
    try:
        resp = await client.get(url, timeout=6.0)
        if resp.status_code == 200:
            data = resp.json()
            raw_models = data.get("models", [])
            valid_models = []
            
            for m in raw_models:
                name = m.get("name", "").replace("models/", "")
                methods = m.get("supportedGenerationMethods", [])
                
                if "generateContent" not in methods:
                    continue
                    
                if any(k in name.lower() for k in EXCLUDE_KEYWORDS):
                    continue
                    
                valid_models.append(name)

            sorted_models = []
            for p in PREFERRED_FAST_MODELS:
                if p in valid_models:
                    sorted_models.append(p)
            for vm in valid_models:
                if vm not in sorted_models:
                    sorted_models.append(vm)

            if sorted_models:
                _CACHED_MODELS[api_key] = sorted_models
                print(f"[Info] Active Fast Models: {sorted_models[:4]}")
                return sorted_models
    except Exception as e:
        print(f"[Warning] Failed to list models: {e}")

    return PREFERRED_FAST_MODELS

async def call_gemini_generate(
    prompt: str,
    api_key: str,
    model: Optional[str] = None,
    temperature: float = 0.1
) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=12.0) as client:
        models_to_try = await get_available_models(api_key, client)
        if model and model in models_to_try:
            models_to_try = [model] + [m for m in models_to_try if m != model]

        last_error = ""

        for m in models_to_try[:3]:
            url = f"{GEMINI_BASE_URL}/models/{m}:generateContent?key={api_key}"
            payload = {
                "contents": [
                    {
                        "parts": [
                            {"text": prompt}
                        ]
                    }
                ],
                "generationConfig": {
                    "temperature": temperature,
                    "responseMimeType": "application/json"
                }
            }

            try:
                response = await client.post(url, json=payload)
                
                if response.status_code == 200:
                    result_json = response.json()
                    candidates = result_json.get("candidates", [])
                    if candidates:
                        content_parts = candidates[0].get("content", {}).get("parts", [])
                        if content_parts:
                            raw_text = content_parts[0].get("text", "")
                            try:
                                return json.loads(raw_text)
                            except json.JSONDecodeError:
                                cleaned = re.sub(r'^```json\s*|\s*```$', '', raw_text.strip(), flags=re.I)
                                return json.loads(cleaned)

                err_text = response.text
                try:
                    err_json = response.json()
                    if "error" in err_json and "message" in err_json["error"]:
                        err_text = err_json["error"]["message"]
                except Exception:
                    pass
                last_error = f"Model {m} ({response.status_code}): {err_text[:120]}"
                print(f"[Notice] {last_error} -> Switching to next fast model immediately...")

            except Exception as e:
                last_error = f"Model {m} ({type(e).__name__}): {str(e)[:100]}"
                print(f"[Notice] {last_error} -> Switching to next model...")

    raise RuntimeError(f"ไม่สามารถเรียกใช้งาน Gemini API ได้: {last_error}")

async def extract_and_format_with_gemini(
    document_sample: str,
    raw_metadata: Dict[str, Any],
    detected_doi: Optional[str],
    detected_pages: Optional[str],
    prototype_type: str,
    prototype_content: str,
    api_key: str,
    model: Optional[str] = None
) -> Dict[str, Any]:
    sample = document_sample[:2500] if document_sample else ""
    
    prompt = f"""
You are an expert academic bibliographer adhering strictly to the Thai University Graduate School Thesis Citation Manual (specifically Kasetsart University / มหาวิทยาลัยเกษตรศาสตร์ - คู่มือการเขียนรายการเอกสารและสิ่งอ้างอิง บทที่ 4).

---
CORE RULES FROM THE THESIS MANUAL:
1. Spacing & Punctuation:
   - Colon (:), Semicolon (;), Comma (,): 1 space after.
   - Period (.): 2 spaces after (except after author initials or abbreviations, which have 1 space after).
   - No spaces before punctuation marks.
2. Author Names:
   - Thai Authors: Full name without inverted order (e.g. 'สมชาย ใจดี'). If 2-3 authors, separate with comma and use 'และ' before last author. If >3 authors, use 'ชื่อคนแรก และคณะ'.
   - English Authors:
     * 1 author: Surname, Initials. (e.g. 'Clark, J. S.')
     * 2 authors: First author is 'Surname, Initials.' and second is 'Initials. Surname' (e.g. 'Schiffman, L. G. and L. L. Kanuk.')
     * 3 authors: 'Surname, Initials., Initials. Surname, and Initials. Surname' (e.g. 'Atweh, B., S. Kemmis, and P. Weeks.')
     * > 3 authors: 'Surname, Initials. et al.'
3. Typography & Titles:
   - Book titles, Journal names, Thesis titles, Report titles MUST BE BOLD (indicate with markdown double asterisks **Title**).
   - Journal Article titles MUST BE IN QUOTATION MARKS: “Title of Article.” (In English articles, use sentence case: only the first word capitalized).
   - Journal Volume/Issue and PAGE NUMBERS format:
     ' **Journal Name**  Volume (Issue): FirstPage-LastPage.' (e.g. ' **วารสารวิจัย มข.**  14 (4): 346-359.' or ' **American Journal of Agriculture Economics**  75 (1): 147-155.').
     CRITICAL: You MUST include both the First Page and Last Page of the paper.
   - Web documents: ' **Title of Document** (Online).  URL, Day Month Year (ที่สืบค้น).'
4. In-Text Citations (การอ้างอิงในเนื้อหา):
   - Thai References (MUST include BOTH First Name and Last Name / ชื่อและนามสกุล):
     * 1 author: (FirstName LastName, Year) e.g. (ธิติยา บงกชเพชร, 2552)
     * 2 authors: (FirstName1 LastName1 และ FirstName2 LastName2, Year) e.g. (สมชาย ใจดี และ สมหญิง รักเรียน, 2565)
     * >= 3 authors (3 or more): (FirstName1 LastName1 และคณะ, Year) e.g. (พิศณี สุดใจ และคณะ, 2568)
     * CRITICAL: ALWAYS include full name (ชื่อและนามสกุล) in Thai in-text citations, even when using "และคณะ"! NEVER omit the surname, and NEVER use "et al."!
   - English References:
     * 1 author: (Surname, Year) e.g. (Clark, 1993)
     * 2 authors: (Surname1 and Surname2, Year)
     * >= 3 authors: (Surname1 et al., Year) e.g. (Clark et al., 1993)

---
RAW DOCUMENT SAMPLE:
{sample}

RAW DETECTED METADATA:
{json.dumps(raw_metadata, ensure_ascii=False, indent=2)}

DETECTED DOI:
{detected_doi or "None"}

DETECTED PRINTED JOURNAL PAGE RANGE (FIRST PAGE TO LAST PAGE):
{detected_pages or raw_metadata.get("pages") or "Check document headers/footers"}

---
USER'S REFERENCE PROTOTYPE:
Mode: {prototype_type}
Content:
{prototype_content}

---
CRITICAL INSTRUCTION FOR PAGE NUMBERS & THAI TEXT REPAIR:
- For journal articles, always provide the full page range (FirstPage-LastPage, e.g. 45-58 or 346-359).
- If DETECTED PRINTED JOURNAL PAGE RANGE is provided, use it!
- PDF font encoding sometimes drops or corrupts Thai tone marks / thanthakhat (e.g. `วิมลวัลย` -> `วิมลวัลย์`, `สงกรานต` -> `สงกรานต์`, `การขนสง` -> `การขนส่ง`, `ผลิตภัณฑ` -> `ผลิตภัณฑ์`, `โลจิสติกส` -> `โลจิสติกส์`). ALWAYS restore proper, standard Thai Unicode spelling in titles, author names, and journal names! Never output box characters (□) or Private Use Area characters.

Strictly output valid JSON:
{{
  "metadata": {{
    "item_type": "journal_article | book | website | thesis | conference | report",
    "authors": ["Author 1", "Author 2"],
    "title": "Exact Title of Work",
    "year": "2558 or 2015",
    "source": "Journal Name / Publisher / Website Name",
    "volume": "12",
    "issue": "2",
    "pages": "45-58",
    "doi": "10.xxxx/yyyy or null",
    "url": "https://... or null"
  }},
  "formatted_citation": "Formatted reference string matching the KU thesis manual and prototype exactly with **bold** on book/journal titles and quotes on article titles, with Volume (Issue): FirstPage-LastPage.",
  "in_text_citation": "Matching in-text citation e.g. (ธิติยา บงกชเพชร, 2552), (พิศณี สุดใจ และคณะ, 2568), or (Clark et al., 1993)",
  "bibtex": "@article{{...}}"
}}
"""
    res = await call_gemini_generate(prompt=prompt, api_key=api_key, model=model)
    if res.get("formatted_citation"):
        res["formatted_citation"] = normalize_thai_pua(res["formatted_citation"])
    meta = res.get("metadata") or {}
    if isinstance(meta.get("authors"), list):
        meta["authors"] = [normalize_thai_pua(str(a)) for a in meta["authors"]]
    for k in ("title", "source", "publisher"):
        if meta.get(k):
            meta[k] = normalize_thai_pua(str(meta[k]))
    in_text = normalize_thai_pua(res.get("in_text_citation") or "")
    if in_text:
        res["in_text_citation"] = enforce_thai_in_text(
            in_text,
            meta,
            res.get("formatted_citation") or ""
        )
    return res
