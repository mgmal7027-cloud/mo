"""FastAPI server for Rased — Arabic Dialect Sentiment, ABSA & Feedback Platform."""

from __future__ import annotations

import base64
import csv
import io
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .db import get_db
from .nlp import get_analyzer

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="راصد | منصة تحليل آراء العملاء بالعامية (Arabic NLP)",
    version="2.0.0",
    description="منصة متكاملة لتحليل مشاعر العملاء باللهجات العربية والفرنكوأراب، ABSA، كشف السخرية، وإدارة الشكاوى.",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    industry: str = Field(default="تجارة إلكترونية", max_length=120)


class SingleAnalyzeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    workspace_id: int = 1
    save_urgent_ticket: bool = True


class BatchAnalyzeRequest(BaseModel):
    texts: list[str] = Field(..., min_length=1, max_length=3000)
    dates: list[str | None] | None = None
    workspace_id: int = 1
    source_name: str = "قائمة نصية"
    save_history: bool = True


class CompareBrandsRequest(BaseModel):
    brand_a_name: str = Field(default="علامتنا التجارية", min_length=1, max_length=100)
    brand_a_texts: list[str] = Field(..., min_length=1, max_length=1500)
    brand_b_name: str = Field(default="المنافس", min_length=1, max_length=100)
    brand_b_texts: list[str] = Field(..., min_length=1, max_length=1500)


class UrlImportRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=1000)
    workspace_id: int = 1


class AiSummaryRequest(BaseModel):
    executive_summary: str
    summary: dict[str, Any]
    category_breakdown: list[dict[str, Any]] = Field(default_factory=list)
    top_negative_keywords: list[dict[str, Any]] = Field(default_factory=list)
    provider: str = "gemini"  # "gemini" | "openai"
    api_key: str = ""


class TicketUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(جديد|قيد المعالجة|تم الحل)$")
    assignee: str = ""
    notes: str = ""


class ApiKeyCreateRequest(BaseModel):
    workspace_id: int = 1
    label: str = Field(default="تكامل متجر", max_length=100)


class FeedbackTrainRequest(BaseModel):
    text: str = Field(..., min_length=2, max_length=2000)
    sentiment: str
    category: str


class ExportCsvRequest(BaseModel):
    rows: list[dict[str, Any]] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _decode_uploaded_bytes(raw_bytes: bytes) -> str:
    if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw_bytes.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for encoding in ("utf-8-sig", "utf-8", "cp1256", "latin-1"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def _read_delimited_df(decoded: str, is_tsv: bool = False) -> pd.DataFrame:
    """Safely parse CSV/TSV including single-column and semicolon-delimited files."""
    if is_tsv:
        return pd.read_csv(io.StringIO(decoded), sep="\t")
    first_line = decoded.splitlines()[0] if decoded.splitlines() else ""
    if ";" in first_line and "," not in first_line:
        return pd.read_csv(io.StringIO(decoded), sep=";")
    if "\t" in first_line and "," not in first_line:
        return pd.read_csv(io.StringIO(decoded), sep="\t")
    try:
        return pd.read_csv(io.StringIO(decoded))
    except Exception:
        try:
            return pd.read_csv(io.StringIO(decoded), sep=None, engine="python")
        except Exception:
            lines = [ln.strip() for ln in decoded.splitlines() if ln.strip()]
            return pd.DataFrame({"التعليق": lines})


def _detect_text_column(
    df: pd.DataFrame, preferred_column: str | None = None, preset: str = "auto"
) -> str:
    if preferred_column and preferred_column in df.columns:
        return preferred_column

    preset_candidates: dict[str, list[str]] = {
        "meta": ["comment", "message", "text", "التعليق", "الرسالة"],
        "google_play": ["review text", "content", "review", "body", "text"],
        "maps": ["review_text", "text", "snippet", "comment", "التعليق"],
    }

    candidate_names = preset_candidates.get(preset, []) + [
        "comment",
        "comments",
        "review",
        "reviews",
        "review_text",
        "review text",
        "content",
        "feedback",
        "text",
        "message",
        "body",
        "التعليق",
        "تعليق",
        "الرأي",
        "راي",
        "الرسالة",
        "المحتوى",
        "النص",
        "الشكوى",
    ]
    lower_map = {str(col).strip().lower(): str(col) for col in df.columns}
    for name in candidate_names:
        if name in lower_map:
            return lower_map[name]

    best_col = str(df.columns[0])
    best_avg_len = -1.0
    for col in df.columns:
        series = df[col].dropna().astype(str)
        if series.empty:
            continue
        avg_len = float(series.str.len().mean())
        if avg_len > best_avg_len:
            best_avg_len = avg_len
            best_col = str(col)
    return best_col


def _detect_date_column(df: pd.DataFrame) -> str | None:
    date_candidates = [
        "date",
        "created_at",
        "timestamp",
        "time",
        "review_date",
        "at",
        "التاريخ",
        "تاريخ",
        "الوقت",
    ]
    lower_map = {str(col).strip().lower(): str(col) for col in df.columns}
    for name in date_candidates:
        if name in lower_map:
            return lower_map[name]
    return None


class _ArabicTextExtractor(HTMLParser):
    """Extract clean visible text blocks from public HTML pages."""

    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self._chunks: list[str] = []
        self._cur: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "noscript", "svg"):
            self._skip = True
        elif tag in ("p", "li", "div", "span", "blockquote", "td", "h1", "h2", "h3"):
            if self._cur:
                self._chunks.append(" ".join(self._cur))
                self._cur = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript", "svg"):
            self._skip = False
        elif tag in ("p", "li", "div", "blockquote", "td"):
            if self._cur:
                self._chunks.append(" ".join(self._cur))
                self._cur = []

    def handle_data(self, data: str) -> None:
        if not self._skip:
            stripped = data.strip()
            if stripped:
                self._cur.append(stripped)

    def get_arabic_lines(self) -> list[str]:
        if self._cur:
            self._chunks.append(" ".join(self._cur))
        arabic_re = re.compile(r"[\u0600-\u06FF]")
        seen: set[str] = set()
        results: list[str] = []
        for chunk in self._chunks:
            cleaned = re.sub(r"\s+", " ", chunk).strip()
            if len(cleaned) >= 12 and arabic_re.search(cleaned) and cleaned not in seen:
                seen.add(cleaned)
                results.append(cleaned)
        return results[:200]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    analyzer = get_analyzer()
    return {"ok": True, **analyzer.get_status()}


@app.get("/api/workspaces")
def list_workspaces() -> dict[str, Any]:
    return {"workspaces": get_db().list_workspaces()}


@app.post("/api/workspaces")
def create_workspace(payload: WorkspaceCreateRequest) -> dict[str, Any]:
    try:
        ws = get_db().create_workspace(payload.name, payload.industry)
        return {"workspace": ws}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"تعذر إنشاء مساحة العمل: {exc}") from exc


@app.post("/api/analyze")
def analyze_single(payload: SingleAnalyzeRequest) -> dict[str, Any]:
    analyzer = get_analyzer()
    try:
        result = analyzer.analyze_one(payload.text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.save_urgent_ticket and result.get("urgency") == "عاجلة":
        ticket = get_db().create_ticket(
            workspace_id=payload.workspace_id,
            text=result["text"],
            sentiment=result["sentiment"],
            category=result["category"],
            urgency=result["urgency"],
            suggested_reply=result["suggested_reply"],
        )
        result["ticket_id"] = ticket["id"]
    return result


@app.post("/api/analyze-batch")
def analyze_batch(payload: BatchAnalyzeRequest) -> dict[str, Any]:
    analyzer = get_analyzer()
    pairs = [
        (t.strip(), payload.dates[i] if payload.dates and i < len(payload.dates) else None)
        for i, t in enumerate(payload.texts)
        if t and t.strip()
    ]
    if not pairs:
        raise HTTPException(status_code=400, detail="قائمة التعليقات فارغة.")

    texts = [p[0] for p in pairs]
    dates = [p[1] for p in pairs]
    report = analyzer.analyze_batch(texts, dates=dates)
    if payload.save_history:
        run_id = get_db().save_run(payload.workspace_id, payload.source_name, report)
        report["run_id"] = run_id
    return report


@app.post("/api/upload-file")
@app.post("/api/upload-csv")
async def upload_file(
    file: UploadFile = File(...),
    column: str | None = Form(default=None),
    preset: str = Form(default="auto"),
    workspace_id: int = Form(default=1),
) -> dict[str, Any]:
    filename = (file.filename or "upload").lower()
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="الملف المرفوع فارغ.")

    texts: list[str] = []
    dates: list[str | None] | None = None
    detected_col = "lines"
    columns: list[str] = ["lines"]

    if filename.endswith(".txt"):
        text_content = _decode_uploaded_bytes(raw)
        texts = [line.strip() for line in text_content.splitlines() if line.strip()]
    elif filename.endswith((".xlsx", ".xls")):
        try:
            df = pd.read_excel(io.BytesIO(raw))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"تعذر قراءة ملف Excel: {exc}") from exc
        if df.empty or len(df.columns) == 0:
            raise HTTPException(status_code=400, detail="ملف Excel لا يحتوي على بيانات.")
        detected_col = _detect_text_column(df, column, preset=preset)
        date_col = _detect_date_column(df)
        columns = [str(c) for c in df.columns]
        subset = df[[detected_col] + ([date_col] if date_col else [])].dropna(
            subset=[detected_col]
        )
        texts = [str(v).strip() for v in subset[detected_col].tolist() if str(v).strip()]
        if date_col:
            dates = [
                str(v).strip() if pd.notna(v) else None
                for v in subset[date_col].tolist()
            ]
    elif filename.endswith((".csv", ".tsv")):
        decoded = _decode_uploaded_bytes(raw)
        try:
            df = _read_delimited_df(decoded, is_tsv=filename.endswith(".tsv"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"تعذر قراءة الملف: {exc}") from exc
        if df.empty or len(df.columns) == 0:
            raise HTTPException(status_code=400, detail="الملف لا يحتوي على بيانات.")
        detected_col = _detect_text_column(df, column, preset=preset)
        date_col = _detect_date_column(df)
        columns = [str(c) for c in df.columns]
        subset = df[[detected_col] + ([date_col] if date_col else [])].dropna(
            subset=[detected_col]
        )
        texts = [str(v).strip() for v in subset[detected_col].tolist() if str(v).strip()]
        if date_col:
            dates = [
                str(v).strip() if pd.notna(v) else None
                for v in subset[date_col].tolist()
            ]
    else:
        raise HTTPException(
            status_code=400,
            detail="صيغة الملف غير مدعومة. يرجى رفع Excel (.xlsx) أو CSV أو TSV أو TXT.",
        )

    if not texts:
        raise HTTPException(status_code=400, detail="الملف لا يحتوي على نصوص صالحة.")

    capped_texts = texts[:3000]
    capped_dates = dates[:3000] if dates else None
    result = get_analyzer().analyze_batch(capped_texts, dates=capped_dates)
    result["detected_column"] = detected_col
    result["columns"] = columns
    run_id = get_db().save_run(workspace_id, file.filename or "ملف مرفوع", result)
    result["run_id"] = run_id
    return result


@app.post("/api/import-url")
async def import_from_url(payload: UrlImportRequest) -> dict[str, Any]:
    """Fetch public web page or JSON feed and analyze extracted Arabic comments."""
    url = payload.url.strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="الرابط يجب أن يبدأ بـ http:// أو https://")

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=12.0) as client:
            resp = await client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 Rased-NLP-Analyzer/2.0"},
            )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"تعذر الاتصال بالرابط: {exc}") from exc

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=400,
            detail=f"الموقع رفض الطلب أو غير متاح (HTTP {resp.status_code}). للمنصات المغلقة استخدم تصدير CSV.",
        )

    extractor = _ArabicTextExtractor()
    extractor.feed(resp.text)
    lines = extractor.get_arabic_lines()
    if not lines:
        raise HTTPException(
            status_code=400,
            detail="لم يتم العثور على تعليقات عربية ظاهرة في الصفحة (قد تتطلب الصفحة تسجيل دخول أو JavaScript).",
        )

    report = get_analyzer().analyze_batch(lines)
    run_id = get_db().save_run(payload.workspace_id, url[:80], report)
    report["run_id"] = run_id
    return report


@app.post("/api/analyze-audio")
async def analyze_audio(
    file: UploadFile = File(...),
    openai_api_key: str = Form(default=""),
    provider: str = Form(default="openai"),
    api_key: str = Form(default=""),
    workspace_id: int = Form(default=1),
) -> dict[str, Any]:
    """Transcribe an uploaded Arabic voice note (OpenAI Whisper or Gemini) and analyze."""
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="الملف الصوتي فارغ.")

    key = (api_key or openai_api_key).strip()
    if not key:
        raise HTTPException(
            status_code=400,
            detail="لتحويل الملفات الصوتية المرفوعة أدخل مفتاح Gemini أو OpenAI في تبويب الإعدادات، أو استخدم الميكروفون المباشر في المتصفح (Chrome/Edge).",
        )

    mime = file.content_type or "audio/webm"
    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            if provider == "gemini":
                b64 = base64.b64encode(raw).decode("ascii")
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}",
                    json={
                        "contents": [
                            {
                                "parts": [
                                    {
                                        "text": "فرّغ هذا التسجيل الصوتي العربي حرفياً كما قيل بدون أي إضافات أو شرح."
                                    },
                                    {"inline_data": {"mime_type": mime, "data": b64}},
                                ]
                            }
                        ]
                    },
                )
                if resp.status_code >= 400:
                    raise HTTPException(status_code=400, detail=f"خطأ من Gemini: {resp.text[:250]}")
                transcript = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            else:
                resp = await client.post(
                    "https://api.openai.com/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {key}"},
                    data={"model": "whisper-1", "language": "ar"},
                    files={"file": (file.filename or "voice.webm", raw, mime)},
                )
                if resp.status_code >= 400:
                    raise HTTPException(status_code=400, detail=f"خطأ من خدمة Whisper: {resp.text[:250]}")
                transcript = resp.json().get("text", "").strip()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"تعذر تحويل الصوت: {exc}") from exc

    if not transcript:
        raise HTTPException(status_code=400, detail="لم يتم استخراج كلام واضح من التسجيل.")

    analysis = get_analyzer().analyze_one(transcript)
    analysis["transcript"] = transcript
    if analysis.get("urgency") == "عاجلة":
        get_db().create_ticket(
            workspace_id=workspace_id,
            text=analysis["text"],
            sentiment=analysis["sentiment"],
            category=analysis["category"],
            urgency=analysis["urgency"],
            suggested_reply=analysis["suggested_reply"],
        )
    return analysis


@app.post("/api/ai-summary")
async def ai_executive_summary(payload: AiSummaryRequest) -> dict[str, Any]:
    """Generate a deep executive summary via optional Gemini/OpenAI API or built-in NLP."""
    key = payload.api_key.strip()
    if not key:
        return {"source": "built-in", "summary": payload.executive_summary}

    prompt = (
        "أنت محلل تجربة عملاء خبير. اكتب ملخصاً تنفيذياً باللغة العربية في 4 نقاط عملية "
        "بناءً على بيانات آراء العملاء التالية:\n"
        f"- الإحصائيات: {payload.summary}\n"
        f"- توزيع الفئات: {payload.category_breakdown}\n"
        f"- أبرز كلمات الشكاوى: {payload.top_negative_keywords}\n"
    )

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            if payload.provider == "openai":
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {key}"},
                    json={
                        "model": "gpt-4o-mini",
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                if resp.status_code >= 400:
                    raise HTTPException(status_code=400, detail=resp.text[:250])
                text = resp.json()["choices"][0]["message"]["content"]
                return {"source": "openai", "summary": text}

            # Default: Gemini API
            resp = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}",
                json={"contents": [{"parts": [{"text": prompt}]}]},
            )
            if resp.status_code >= 400:
                raise HTTPException(status_code=400, detail=resp.text[:250])
            candidates = resp.json().get("candidates", [])
            text = candidates[0]["content"]["parts"][0]["text"]
            return {"source": "gemini", "summary": text}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"تعذر الاتصال بنموذج الذكاء الاصطناعي: {exc}") from exc


@app.post("/api/compare")
def compare_competitors(payload: CompareBrandsRequest) -> dict[str, Any]:
    texts_a = [t.strip() for t in payload.brand_a_texts if t and t.strip()]
    texts_b = [t.strip() for t in payload.brand_b_texts if t and t.strip()]
    if not texts_a or not texts_b:
        raise HTTPException(
            status_code=400, detail="يجب إدخال تعليقات لكل من علامتك التجارية والمنافس."
        )
    return get_analyzer().compare_brands(
        payload.brand_a_name, texts_a, payload.brand_b_name, texts_b
    )


@app.get("/api/history")
def get_history(workspace_id: int = 1) -> dict[str, Any]:
    return {"runs": get_db().list_runs(workspace_id)}


@app.get("/api/history/{run_id}")
def get_history_run(run_id: int) -> dict[str, Any]:
    run = get_db().get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="السجل غير موجود.")
    return run


@app.get("/api/tickets")
def list_tickets(workspace_id: int = 1, status: str = "ALL") -> dict[str, Any]:
    return {"tickets": get_db().list_tickets(workspace_id, status)}


@app.patch("/api/tickets/{ticket_id}")
def update_ticket(ticket_id: int, payload: TicketUpdateRequest) -> dict[str, Any]:
    updated = get_db().update_ticket(
        ticket_id, payload.status, payload.assignee, payload.notes
    )
    if not updated:
        raise HTTPException(status_code=404, detail="التذكرة غير موجودة.")
    return {"ticket": updated}


@app.get("/api/keys")
def list_keys(workspace_id: int = 1) -> dict[str, Any]:
    return {"keys": get_db().list_api_keys(workspace_id)}


@app.post("/api/keys")
def create_key(payload: ApiKeyCreateRequest) -> dict[str, Any]:
    return {"key": get_db().create_api_key(payload.workspace_id, payload.label)}


@app.delete("/api/keys/{key_id}")
def delete_key(key_id: int) -> dict[str, Any]:
    get_db().delete_api_key(key_id)
    return {"deleted": True}


@app.post("/api/v1/webhook/analyze")
def webhook_analyze(
    payload: SingleAnalyzeRequest,
    x_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    """Authenticated REST endpoint for external stores (Shopify, WooCommerce, Salla)."""
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header")
    ws_id = get_db().verify_api_key(x_api_key)
    if ws_id is None:
        raise HTTPException(status_code=403, detail="Invalid API Key")

    result = get_analyzer().analyze_one(payload.text)
    if result.get("urgency") == "عاجلة":
        ticket = get_db().create_ticket(
            workspace_id=ws_id,
            text=result["text"],
            sentiment=result["sentiment"],
            category=result["category"],
            urgency=result["urgency"],
            suggested_reply=result["suggested_reply"],
        )
        result["ticket_id"] = ticket["id"]
    result["workspace_id"] = ws_id
    return result


@app.post("/api/feedback-train")
def feedback_train(payload: FeedbackTrainRequest) -> dict[str, Any]:
    analyzer = get_analyzer()
    try:
        return analyzer.add_feedback_and_retrain(
            payload.text, payload.sentiment, payload.category
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/export-csv")
def export_csv(payload: ExportCsvRequest) -> StreamingResponse:
    if not payload.rows:
        raise HTTPException(status_code=400, detail="لا توجد نتائج للتصدير.")

    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(
        [
            "التعليق",
            "المشاعر",
            "نسبة الثقة %",
            "التصنيف",
            "اللهجة",
            "سخرية؟",
            "الأولوية",
            "الرد المقترح",
        ]
    )
    for row in payload.rows:
        writer.writerow(
            [
                row.get("text", ""),
                row.get("sentiment", ""),
                row.get("confidence", ""),
                row.get("category", ""),
                row.get("dialect", ""),
                "نعم" if row.get("is_sarcastic") else "لا",
                row.get("urgency", ""),
                row.get("suggested_reply", ""),
            ]
        )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=arabic_sentiment_report.csv"},
    )
