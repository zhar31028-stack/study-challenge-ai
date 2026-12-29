import os, json, asyncio, httpx
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()
app = FastAPI(title="Study Challenge AI")
app.mount("/static", StaticFiles(directory="static"), name="static")

ALLOWED = {".pdf", ".docx", ".pptx", ".txt", ".md"}
MAX_BYTES = 50 * 1024 * 1024
MIME_MAP = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".txt": "text/plain",
    ".md": "text/markdown",
}

DIFFICULTY_RULES = {
    "easy": "Direct recall questions.",
    "medium": "Application questions requiring 1-2 steps from the notes.",
    "hard": (
        "University exam level: multi-step reasoning, edge cases, "
        "compare/contrast, plausible distractors based on common misconceptions, "
        "no direct copy-paste definitions."
    ),
    "mixed": (
        "Balanced exam mix tilted toward analytical and multi-step questions "
        "with plausible distractors and minimal direct recall."
    ),
}

DIFFICULTY_MAP = {
    "easy": "easy",
    "سهل": "easy",
    "medium": "medium",
    "متوسط": "medium",
    "hard": "hard",
    "صعب": "hard",
    "mixed": "mixed",
    "متنوع": "mixed",
}

def get_difficulty_rule(difficulty: str | None) -> str:
    value = (difficulty or "mixed").strip().lower()
    key = DIFFICULTY_MAP.get(value, value if value in DIFFICULTY_RULES else "mixed")
    return DIFFICULTY_RULES[key]

def _extract_json(raw_text: str) -> dict:
    c = raw_text.strip()
    fence = chr(96) * 3
    if c.startswith(fence):
        lines = c.splitlines()[1:]
        if lines and lines[-1].strip() == fence:
            lines = lines[:-1]
        c = "\n".join(lines).strip()
    return json.loads(c)

def _normalize_questions(raw_questions: list) -> list:
    normalized = []
    for item in raw_questions or []:
        if not isinstance(item, dict):
            continue
        q_en = item.get("question_en") or item.get("question") or item.get("question_ar") or ""
        q_ar = item.get("question_ar") or q_en

        opts_en = item.get("options_en") or item.get("options") or item.get("options_ar") or []
        opts_ar = item.get("options_ar") or opts_en
        opts_en = [str(x) for x in opts_en][:4]
        opts_ar = [str(x) for x in opts_ar][:4]
        while len(opts_en) < 4:
            opts_en.append("")
        while len(opts_ar) < 4:
            opts_ar.append("")

        idx = item.get("correct_index")
        if idx is None:
            ca = item.get("correct_answer")
            if isinstance(ca, int):
                idx = ca - 1 if ca in (1, 2, 3, 4) else ca
            elif isinstance(ca, str):
                ca_s = ca.strip()
                if ca_s in opts_en:
                    idx = opts_en.index(ca_s)
                elif ca_s in opts_ar:
                    idx = opts_ar.index(ca_s)
                elif ca_s.isdigit():
                    n = int(ca_s)
                    idx = n - 1 if n in (1, 2, 3, 4) else n
        if idx not in (0, 1, 2, 3):
            idx = 0

        normalized.append({
            "question_ar": str(q_ar),
            "question_en": str(q_en),
            "options_ar": opts_ar,
            "options_en": opts_en,
            "correct_index": idx,
            "explanation_ar": str(item.get("explanation_ar") or item.get("explanation") or ""),
            "explanation_en": str(item.get("explanation_en") or item.get("explanation") or ""),
        })
    return normalized

@app.get("/")
def home():
    return FileResponse("static/index.html")

@app.post("/api/generate")
async def generate_quiz(file: UploadFile = File(...), count: int = Form(15), difficulty: str = Form("mixed")):
    api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    if not api_key:
        raise HTTPException(503, "GEMINI_API_KEY is missing in .env")
    ext = os.path.splitext(file.filename or "notes")[1].lower()
    if ext not in ALLOWED:
        raise HTTPException(400, "Unsupported file type")
    data = await file.read()
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(400, "Empty or too large file")
    mime = MIME_MAP.get(ext) or file.content_type or "application/octet-stream"
    model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
    q_count = max(5, min(count, 40))
    difficulty_rule = get_difficulty_rule(difficulty)
    prompt = (
        f"Create {q_count} MCQs ({difficulty}) from the attached file. "
        f"Difficulty rules: {difficulty_rule} "
        "Stay strictly grounded in the uploaded file, avoid copy-paste definitions when higher difficulty is requested, "
        "and explain briefly why the correct answer holds and why close distractors fail. "
        "Return JSON only with keys: title_ar, title_en, questions. "
        "Each question must have: question_ar, question_en, options_ar (4 items), options_en (4 items), "
        "correct_index (0..3), explanation_ar, explanation_en."
    )
    async with httpx.AsyncClient(timeout=120.0) as client:
        up = await client.post(
            "https://generativelanguage.googleapis.com/upload/v1beta/files",
            params={"key": api_key},
            headers={"X-Goog-Upload-Protocol": "multipart"},
            files={
                "metadata": ("metadata.json", json.dumps({"file": {"display_name": file.filename or "notes"}}), "application/json"),
                "file": (file.filename or "notes", data, mime),
            },
        )
        if up.status_code >= 400:
            raise HTTPException(502, up.text)
        info = up.json().get("file", up.json())
        gen = None
        for attempt in range(3):
            gen = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": api_key},
                json={
                    "contents": [{"role": "user", "parts": [{"file_data": {"mime_type": info.get("mimeType") or mime, "file_uri": info["uri"]}}, {"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3},
                },
            )
            if gen.status_code not in (429, 503):
                break
            await asyncio.sleep(2 * (attempt + 1))
        if gen.status_code >= 400:
            raise HTTPException(502, gen.text)
        parts = gen.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
        raw = "".join(p.get("text", "") for p in parts if "text" in p)
        data_json = _extract_json(raw)
        if isinstance(data_json, list):
            raw_questions = data_json
            title_ar = "تحدّي الملزمة"
            title_en = "Notes Challenge"
        elif isinstance(data_json, dict):
            raw_questions = data_json.get("questions", [])
            title_ar = data_json.get("title_ar", "تحدّي الملزمة")
            title_en = data_json.get("title_en", "Notes Challenge")
        else:
            return JSONResponse(status_code=502, content={"detail": "Unexpected JSON structure from model"})

        questions = _normalize_questions(raw_questions)
        if not questions:
            return JSONResponse(status_code=502, content={"detail": "No valid questions returned"})
        return {
            "title_ar": title_ar,
            "title_en": title_en,
            "questions": questions,
        }