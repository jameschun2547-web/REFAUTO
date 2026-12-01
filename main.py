import os
import io
import re
import json
import uuid
from datetime import datetime
from urllib.parse import quote
from typing import List, Optional, Dict, Any
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Body
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
import docx
from docx.shared import Inches, Pt, RGBColor

from services.extractor import extract_from_pdf, extract_from_docx, extract_from_url
from services.gemini_client import extract_and_format_with_gemini, call_gemini_generate
from services.template_engine import PRESET_TEMPLATES, ITEM_TYPES, render_template, format_citation_for_type, enforce_thai_in_text

HISTORY_FILE = "saved_references.json"
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

def save_uploaded_file(content: bytes, filename: str) -> str:
    safe_base = re.sub(r'[^\w\-. \u0E00-\u0E7F]', '_', os.path.basename(filename))
    stored_name = f"{uuid.uuid4().hex[:8]}_{safe_base}"
    file_path = os.path.join(UPLOAD_DIR, stored_name)
    with open(file_path, "wb") as f:
        f.write(content)
    return f"/api/files/{quote(stored_name)}"

app = FastAPI(title="AutoRef - Smart Citation Generator", version="1.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_effective_api_key(client_key: Optional[str] = None) -> Optional[str]:
    if client_key and client_key.strip():
        return client_key.strip()
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    return env_key if env_key else None

def load_history_from_disk() -> List[Dict[str, Any]]:
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception as e:
            print(f"[Warning] Failed to load history: {e}")
    return []

def save_history_to_disk(items: List[Dict[str, Any]]):
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[Warning] Failed to save history: {e}")

@app.get("/api/files/{stored_name}")
def view_uploaded_file(stored_name: str):
    safe_name = os.path.basename(stored_name)
    file_path = os.path.join(UPLOAD_DIR, safe_name)
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="ไม่พบไฟล์ต้นฉบับ")
    ext = safe_name.lower().split(".")[-1]
    media_type = "application/pdf" if ext == "pdf" else "application/octet-stream"
    return FileResponse(
        file_path,
        media_type=media_type,
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(safe_name)}"}
    )

@app.get("/api/presets")
def get_presets():
    return {"presets": PRESET_TEMPLATES, "item_types": ITEM_TYPES}

@app.get("/api/item-types")
def get_item_types():
    return {"item_types": ITEM_TYPES}

class ReclassifyRequest(BaseModel):
    item_type: str
    metadata: Dict[str, Any]
    api_key: Optional[str] = None

@app.post("/api/reclassify")
async def reclassify(data: ReclassifyRequest):
    data.metadata["item_type"] = data.item_type
    active_key = get_effective_api_key(data.api_key)
    
    type_label = ITEM_TYPES.get(data.item_type, {}).get("label", data.item_type)
    
    if active_key:
        try:
            prompt = f"""
Reformat the following metadata strictly as a {type_label} according to the Kasetsart University (KU) Graduate School Thesis citation format (คู่มือ มก. บทที่ 4).

RULES FOR {data.item_type.upper()}:
- If journal_article: Author.  Year.  “Article Title.”  **Journal Name**  Volume (Issue): Pages.
- If book: Author.  Year.  **Book Title.**  Edition.  City: Publisher.
- If thesis: Author.  Year.  **Thesis Title.**  Degree, University.
- If website: Author.  Year.  **Document Title** (Online).  URL, Day Month Year (accessed date).
- If conference: Author.  Year.  “Paper Title.”  In  **Conference Title.**  City: Publisher, Pages.
- If report: Author.  Year.  **Report Title.**  City: Publisher.

IN-TEXT CITATION RULE:
- For Thai references, ALWAYS include BOTH First Name and Last Name (ชื่อและนามสกุล) in in-text citations:
  * 1 author: (ชื่อ นามสกุล, ปี) e.g. (ธิติยา บงกชเพชร, 2552)
  * 2 authors: (ชื่อ1 นามสกุล1 และ ชื่อ2 นามสกุล2, ปี)
  * >=3 authors: (ชื่อ1 นามสกุล1 และคณะ, ปี) e.g. (พิศณี สุดใจ และคณะ, 2568)
- NEVER use "et al." for Thai references.

METADATA:
{json.dumps(data.metadata, ensure_ascii=False, indent=2)}

Output JSON:
{{
  "formatted_citation": "Formatted reference string with **bold** on titles/journals and quotes on article titles",
  "in_text_citation": "Matching in-text citation e.g. (ธิติยา บงกชเพชร, 2552) or (พิศณี สุดใจ และคณะ, 2568) or (Clark et al., 1993)"
}}
"""
            res = await call_gemini_generate(prompt=prompt, api_key=active_key)
            formatted_cit = res.get("formatted_citation", "")
            in_text_cit = enforce_thai_in_text(res.get("in_text_citation", ""), data.metadata, formatted_cit)
            return {
                "success": True,
                "item_type": data.item_type,
                "formatted_citation": formatted_cit,
                "in_text_citation": in_text_cit
            }
        except Exception as e:
            print(f"[Warning] Reclassify AI failed: {e}")

    # Fallback template formatter for this item type
    formatted = format_citation_for_type(data.item_type, data.metadata)
    in_text = render_template(PRESET_TEMPLATES["ku_thesis"]["in_text_template"], data.metadata)
    return {
        "success": True,
        "item_type": data.item_type,
        "formatted_citation": formatted,
        "in_text_citation": in_text
    }

@app.get("/api/history")
def get_history():
    return {"history": load_history_from_disk()}

class SaveHistoryRequest(BaseModel):
    citations: List[Dict[str, Any]]

@app.post("/api/history")
def save_history(data: SaveHistoryRequest):
    save_history_to_disk(data.citations)
    return {"status": "success", "count": len(data.citations)}

class TestKeyRequest(BaseModel):
    api_key: str

@app.post("/api/test-key")
async def test_key(data: TestKeyRequest):
    if not data.api_key:
        raise HTTPException(status_code=400, detail="กรุณาระบุ API Key")
    try:
        res = await call_gemini_generate(
            prompt="Respond in JSON: {\"status\": \"ok\", \"message\": \"API Key is valid\"}",
            api_key=data.api_key.strip(),
            temperature=0.0
        )
        return {"status": "success", "message": "API Key ใช้งานได้สมบูรณ์!", "detail": res}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"API Key ไม่ถูกต้องหรือมีข้อผิดพลาด: {str(e)}")

class UrlExtractRequest(BaseModel):
    url: str
    prototype_type: str = "example"
    prototype_content: str
    api_key: Optional[str] = None

@app.post("/api/extract/url")
async def process_url(data: UrlExtractRequest):
    if not data.url or not data.url.strip():
        raise HTTPException(status_code=400, detail="กรุณาระบุ URL ของเว็บไซต์")
    
    try:
        extracted = await extract_from_url(data.url.strip())
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"ไม่สามารถดึงข้อมูลจากเว็บไซต์ได้: {str(e)}")

    api_key = get_effective_api_key(data.api_key)
    
    if api_key:
        try:
            gemini_res = await extract_and_format_with_gemini(
                document_sample=extracted["text_sample"],
                raw_metadata=extracted["raw_metadata"],
                detected_doi=extracted.get("detected_doi"),
                detected_pages=extracted.get("detected_pages"),
                prototype_type=data.prototype_type,
                prototype_content=data.prototype_content,
                api_key=api_key
            )
            if not gemini_res["metadata"].get("url"):
                gemini_res["metadata"]["url"] = extracted["url"]
            res_item = {
                "id": uuid.uuid4().hex[:12],
                "created_at": datetime.now().isoformat(),
                "success": True,
                "source": extracted["url"],
                "source_type": "url",
                "metadata": gemini_res["metadata"],
                "formatted_citation": gemini_res["formatted_citation"],
                "in_text_citation": gemini_res.get("in_text_citation", ""),
                "bibtex": gemini_res.get("bibtex", ""),
                "ai_powered": True
            }
            # Append to disk history
            history = load_history_from_disk()
            history.append(res_item)
            save_history_to_disk(history)
            return res_item
        except Exception as e:
            print(f"[Warning] Gemini call failed: {e}")

    # Heuristic fallback
    raw_m = extracted["raw_metadata"]
    meta = {
        "item_type": "website",
        "authors": [raw_m.get("author")] if raw_m.get("author") else [],
        "title": raw_m.get("title") or "ไม่ระบุชื่อเรื่อง",
        "year": str(raw_m.get("published_date") or "")[:4],
        "source": raw_m.get("site_name") or "",
        "volume": "",
        "issue": "",
        "pages": "",
        "doi": extracted.get("detected_doi") or "",
        "url": extracted["url"]
    }

    template_str = data.prototype_content if data.prototype_type == "template" else PRESET_TEMPLATES["ku_thesis"]["template"]
    formatted = render_template(template_str, meta)
    
    res_item = {
        "id": uuid.uuid4().hex[:12],
        "created_at": datetime.now().isoformat(),
        "success": True,
        "source": extracted["url"],
        "source_type": "url",
        "metadata": meta,
        "formatted_citation": formatted,
        "in_text_citation": render_template(PRESET_TEMPLATES["ku_thesis"]["in_text_template"], meta),
        "bibtex": "",
        "ai_powered": False,
        "warning": "ประมวลผลด้วย Heuristic Local"
    }
    history = load_history_from_disk()
    history.append(res_item)
    save_history_to_disk(history)
    return res_item

@app.post("/api/extract/file")
async def process_file(
    file: UploadFile = File(...),
    prototype_type: str = Form("example"),
    prototype_content: str = Form(...),
    api_key: Optional[str] = Form(None)
):
    try:
        content = await file.read()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"ไม่สามารถอ่านไฟล์ที่อัปโหลดได้: {str(e)}")

    filename = file.filename or "document.pdf"
    ext = filename.lower().split(".")[-1]

    try:
        if ext == "pdf":
            extracted = extract_from_pdf(content, filename=filename)
        elif ext in ["doc", "docx"]:
            extracted = extract_from_docx(content, filename=filename)
        else:
            raise HTTPException(status_code=400, detail="รองรับเฉพาะไฟล์ .pdf และ .docx เท่านั้น")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"ไม่สามารถอ่านโครงสร้างเอกสาร: {str(e)}")

    file_url = save_uploaded_file(content, filename)
    active_key = get_effective_api_key(api_key)

    if active_key:
        try:
            gemini_res = await extract_and_format_with_gemini(
                document_sample=extracted["text_sample"],
                raw_metadata=extracted["raw_metadata"],
                detected_doi=extracted.get("detected_doi"),
                detected_pages=extracted.get("detected_pages"),
                prototype_type=prototype_type,
                prototype_content=prototype_content,
                api_key=active_key
            )
            res_item = {
                "id": uuid.uuid4().hex[:12],
                "created_at": datetime.now().isoformat(),
                "success": True,
                "source": filename,
                "source_type": ext,
                "file_url": file_url,
                "metadata": gemini_res["metadata"],
                "formatted_citation": gemini_res["formatted_citation"],
                "in_text_citation": gemini_res.get("in_text_citation", ""),
                "bibtex": gemini_res.get("bibtex", ""),
                "ai_powered": True
            }
            history = load_history_from_disk()
            history.append(res_item)
            save_history_to_disk(history)
            return res_item
        except Exception as e:
            print(f"[Warning] Gemini call failed: {e}. Falling back to heuristic.")

    # Heuristic fallback
    raw_m = extracted["raw_metadata"]
    heur = extracted.get("heuristic", {})

    raw_authors = raw_m.get("author")
    if isinstance(raw_authors, str) and raw_authors.strip():
        authors = [a.strip() for a in raw_authors.split(",") if a.strip()]
    elif isinstance(raw_authors, list):
        authors = raw_authors
    else:
        authors = heur.get("authors", [])

    title = raw_m.get("title") or heur.get("title") or filename.rsplit(".", 1)[0]
    year = str(raw_m.get("year") or heur.get("year") or "")
    volume = str(raw_m.get("volume") or heur.get("volume") or "")
    issue = str(raw_m.get("issue") or heur.get("issue") or "")
    pages = str(extracted.get("detected_pages") or raw_m.get("pages") or "")

    meta = {
        "item_type": "journal_article" if ext == "pdf" else "document",
        "authors": authors,
        "title": title,
        "year": year,
        "source": raw_m.get("site_name") or "",
        "volume": volume,
        "issue": issue,
        "pages": pages,
        "doi": extracted.get("detected_doi") or "",
        "url": ""
    }

    template_str = prototype_content if prototype_type == "template" else PRESET_TEMPLATES["ku_thesis"]["template"]
    formatted = render_template(template_str, meta)
    
    res_item = {
        "id": uuid.uuid4().hex[:12],
        "created_at": datetime.now().isoformat(),
        "success": True,
        "source": filename,
        "source_type": ext,
        "file_url": file_url,
        "metadata": meta,
        "formatted_citation": formatted,
        "in_text_citation": render_template(PRESET_TEMPLATES["ku_thesis"]["in_text_template"], meta),
        "bibtex": "",
        "ai_powered": False,
        "warning": "ประมวลผลด้วย Heuristic Local"
    }
    history = load_history_from_disk()
    history.append(res_item)
    save_history_to_disk(history)
    return res_item

class ReformatRequest(BaseModel):
    metadata: Dict[str, Any]
    prototype_type: str
    prototype_content: str
    api_key: Optional[str] = None

@app.post("/api/format-again")
async def reformat(data: ReformatRequest):
    active_key = get_effective_api_key(data.api_key)
    
    if active_key:
        try:
            prompt = f"""
Reformat the following bibliographic metadata strictly adhering to the Kasetsart University (KU) thesis reference format and the USER'S PROTOTYPE.

METADATA:
{json.dumps(data.metadata, ensure_ascii=False, indent=2)}

USER'S REFERENCE PROTOTYPE:
Mode: {data.prototype_type}
Content:
{data.prototype_content}

Output JSON format:
{{
  "formatted_citation": "formatted reference string (**bold** on journal/book titles, quotes on article titles, 2 spaces after periods)",
  "in_text_citation": "matching in-text citation e.g. (ธิติยา บงกชเพชร, 2552) or (พิศณี สุดใจ และคณะ, 2568) — include full name (ชื่อและนามสกุล) and NEVER use et al. for Thai references"
}}
"""
            res = await call_gemini_generate(prompt=prompt, api_key=active_key)
            formatted_cit = res.get("formatted_citation", "")
            in_text_cit = enforce_thai_in_text(res.get("in_text_citation", ""), data.metadata, formatted_cit)
            return {
                "success": True,
                "formatted_citation": formatted_cit,
                "in_text_citation": in_text_cit
            }
        except Exception as e:
            print(f"[Warning] Reformat AI failed: {e}")

    template_str = data.prototype_content if data.prototype_type == "template" else PRESET_TEMPLATES["ku_thesis"]["template"]
    formatted = render_template(template_str, data.metadata)
    in_text = render_template(PRESET_TEMPLATES["ku_thesis"]["in_text_template"], data.metadata)
    return {
        "success": True,
        "formatted_citation": formatted,
        "in_text_citation": in_text
    }

class ExportDocxRequest(BaseModel):
    citations: List[str]
    title: str = "บรรณานุกรม"

@app.post("/api/export/docx")
def export_docx(data: ExportDocxRequest):
    doc = docx.Document()
    
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.5)
        section.right_margin = Inches(1.0)

    heading = doc.add_paragraph()
    heading.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.CENTER
    run_heading = heading.add_run(data.title)
    run_heading.font.name = "TH Sarabun PSK" if any(re.search(r'[\u0E00-\u0E7F]', c) for c in data.citations) else "Times New Roman"
    run_heading.font.size = Pt(18)
    run_heading.font.bold = True
    heading.paragraph_format.space_after = Pt(12)

    font_name = "TH Sarabun PSK" if any(re.search(r'[\u0E00-\u0E7F]', c) for c in data.citations) else "Times New Roman"
    font_size = Pt(16) if font_name == "TH Sarabun PSK" else Pt(12)

    for item in data.citations:
        if not item or not item.strip():
            continue
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.5)
        p.paragraph_format.first_line_indent = Inches(-0.5)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1.0

        tokens = re.split(r'(\*\*[^*]+\*\*|\*[^*]+\*)', item.strip())
        for token in tokens:
            if not token:
                continue
            if token.startswith('**') and token.endswith('**') and len(token) > 4:
                run = p.add_run(token[2:-2])
                run.bold = True
            elif token.startswith('*') and token.endswith('*') and len(token) > 2:
                run = p.add_run(token[1:-1])
                run.italic = True
            else:
                run = p.add_run(token)
            run.font.name = font_name
            run.font.size = font_size

    output_stream = io.BytesIO()
    doc.save(output_stream)
    output_stream.seek(0)

    headers = {
        'Content-Disposition': 'attachment; filename="References.docx"'
    }
    return StreamingResponse(
        output_stream,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers=headers
    )

os.makedirs("static", exist_ok=True)
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    host = os.environ.get("HOST", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
    uvicorn.run("main:app", host=host, port=port, reload=False)
