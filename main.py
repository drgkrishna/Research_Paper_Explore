import os
import json
import re
import pdfplumber
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from ibm_watsonx_ai import APIClient, Credentials
from ibm_watsonx_ai.foundation_models import ModelInference
from ibm_watsonx_ai.metanames import GenTextParamsMetaNames as GenParams
import tempfile

load_dotenv()

app = FastAPI(title="Research Companion AI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── In-memory paper store ─────────────────────────────────────────────────────
paper_store: dict[str, str] = {}

# ── WatsonX client ────────────────────────────────────────────────────────────
def get_model() -> ModelInference:
    api_key    = os.getenv("WATSONX_API_KEY", "")
    project_id = os.getenv("WATSONX_PROJECT_ID", "")
    url        = os.getenv("WATSONX_URL", "https://us-south.ml.cloud.ibm.com")

    if not api_key or api_key.startswith("your-"):
        raise HTTPException(status_code=500, detail="WATSONX_API_KEY is not set in .env file.")
    if not project_id or project_id.startswith("your-"):
        raise HTTPException(status_code=500, detail="WATSONX_PROJECT_ID is not set in .env file.")

    credentials = Credentials(url=url, api_key=api_key)
    client = APIClient(credentials=credentials, project_id=project_id)

    return ModelInference(
        model_id="ibm/granite-4-h-small",
        api_client=client,
        params={
            GenParams.MAX_NEW_TOKENS: 900,
            GenParams.TEMPERATURE:    0.2,
            GenParams.MIN_NEW_TOKENS: 10,
        },
        project_id=project_id,
    )

def call_granite(prompt: str) -> str:
    """Call WatsonX Granite and return the text response."""
    try:
        model = get_model()
        response = model.generate_text(prompt=prompt)
        return response.strip()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"WatsonX error: {str(e)}")

def extract_json(raw: str) -> dict:
    """Robustly extract a JSON object from model output."""
    # Strip markdown code fences if present
    raw = re.sub(r"^```(?:json)?", "", raw.strip(), flags=re.MULTILINE)
    raw = re.sub(r"```$", "", raw.strip(), flags=re.MULTILINE)
    raw = raw.strip()
    # Find first { ... } block
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise HTTPException(status_code=500, detail=f"Model did not return valid JSON. Response: {raw[:400]}")
    try:
        return json.loads(match.group())
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=500, detail=f"JSON parse error: {e}. Raw: {raw[:400]}")

# ── Serve frontend ────────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def index():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()

# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    api_key    = os.getenv("WATSONX_API_KEY", "")
    project_id = os.getenv("WATSONX_PROJECT_ID", "")
    return {
        "status":         "ok",
        "api_key_set":    bool(api_key and not api_key.startswith("your-")),
        "project_id_set": bool(project_id and not project_id.startswith("your-")),
        "model":          "ibm/granite-4-h-small",
    }

# ── Extract text from PDF ─────────────────────────────────────────────────────
def extract_pdf_text(file_bytes: bytes) -> str:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name

    text = ""
    try:
        with pdfplumber.open(tmp_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
    finally:
        os.unlink(tmp_path)

    return text.strip()

# ── Analyze with Granite ──────────────────────────────────────────────────────
def analyze_paper(text: str, filename: str) -> dict:
    truncated = text[:8000]  # Granite context window is smaller than GPT-4

    prompt = f"""You are a research paper analyst. Analyze the research paper text below and return a single valid JSON object with exactly these keys:

"title": string (paper title, or filename if not found),
"summary": string (2-4 sentence concise summary),
"objective": string (core research objective),
"methodology": array of strings (key methods and techniques),
"datasets": array of strings (all datasets mentioned),
"algorithms": array of strings (all algorithms and models mentioned),
"metrics": array of objects with keys "metric", "proposed", "baseline", "delta" (use "N/A" if unavailable),
"limitations": array of strings (acknowledged limitations),
"conclusions": string (key conclusions),
"future": array of strings (future research directions)

Use empty array [] or "Not reported in the paper." if information is absent.
Return ONLY the JSON object. No explanation. No markdown.

Filename: {filename}

Paper text:
{truncated}

JSON:
"""

    raw = call_granite(prompt)
    return extract_json(raw)

# ── Q&A with Granite ──────────────────────────────────────────────────────────
def ask_question(paper_text: str, question: str) -> str:
    truncated = paper_text[:6000]

    prompt = f"""You are a research assistant. Answer the question below using ONLY the information in the paper text provided.
If the answer is not in the paper, say: "This information is not reported in the paper."
Be concise and use bullet points where appropriate.

Question: {question}

Paper text:
{truncated}

Answer:
"""

    return call_granite(prompt)

# ── API: Upload & analyze PDF ─────────────────────────────────────────────────
@app.post("/upload")
async def upload_paper(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    file_bytes = await file.read()
    if len(file_bytes) > 20 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large. Maximum 20 MB.")

    text = extract_pdf_text(file_bytes)
    if not text or len(text) < 100:
        raise HTTPException(status_code=422, detail="Could not extract readable text. The PDF may be a scanned image.")

    analysis = analyze_paper(text, file.filename)
    analysis["filename"]   = file.filename
    analysis["char_count"] = len(text)

    paper_store[file.filename] = text
    return JSONResponse(content=analysis)

# ── API: Ask a question ───────────────────────────────────────────────────────
@app.post("/ask")
async def ask(payload: dict):
    filename = payload.get("filename", "")
    question = payload.get("question", "").strip()

    if not filename or filename not in paper_store:
        raise HTTPException(status_code=404, detail="Paper not found. Please re-upload it.")
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    answer = ask_question(paper_store[filename], question)
    return JSONResponse(content={"answer": answer})

# ── API: Compare papers ───────────────────────────────────────────────────────
@app.post("/compare")
async def compare(payload: dict):
    filenames = payload.get("filenames", [])
    if len(filenames) < 2:
        raise HTTPException(status_code=400, detail="Provide at least 2 filenames to compare.")

    for fn in filenames:
        if fn not in paper_store:
            raise HTTPException(status_code=404, detail=f"Paper '{fn}' not found. Please re-upload.")

    combined = "\n\n---\n\n".join(
        [f"Paper {i+1} ({filenames[i]}):\n{paper_store[fn][:3000]}"
         for i, fn in enumerate(filenames)]
    )

    prompt = f"""Compare the following research papers and return a single valid JSON object with keys:
"themes": string (common themes),
"differences": string (key differences in approach or results),
"best_performing": string (which paper has better results and why),
"synthesis": string (2-3 sentence overall synthesis)

Return ONLY the JSON object. No explanation. No markdown.

{combined}

JSON:
"""

    raw = call_granite(prompt)
    return JSONResponse(content=extract_json(raw))
