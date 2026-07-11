# Research Companion AI

A working web application that lets you upload research papers (PDF) and get structured AI-powered analysis using GPT-4o mini.

## Features
- **Real PDF upload** — extracts actual text from your paper
- **AI Analysis** — Summary, Objective, Methodology, Datasets, Algorithms, Metrics, Limitations, Conclusions, Future Directions
- **Q&A** — Ask freeform questions about any uploaded paper
- **Compare** — Side-by-side comparison of multiple papers with AI synthesis
- **Literature Review** — Auto-generated structured review

---

## Prerequisites
- Python 3.9+
- An OpenAI API key → https://platform.openai.com/api-keys

---

## Setup & Run

### 1. Clone / open the project folder
```
cd research-companion
```

### 2. Create a virtual environment
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac / Linux
source venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Add your OpenAI API key
Copy `.env.example` to `.env` and fill in your key:
```bash
copy .env.example .env        # Windows
cp .env.example .env          # Mac/Linux
```
Open `.env` and replace `sk-your-openai-api-key-here` with your real key.

### 5. Run the server
```bash
uvicorn main:app --reload
```

### 6. Open in browser
```
http://localhost:8000
```

---

## Project Structure
```
research-companion/
├── main.py          ← FastAPI backend (PDF parsing + OpenAI API)
├── index.html       ← Frontend (served by FastAPI)
├── requirements.txt ← Python dependencies
├── .env             ← Your API key (never commit this)
└── .env.example     ← Template
```

---

## API Endpoints
| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Serves the frontend |
| POST | `/upload` | Upload a PDF, returns structured analysis JSON |
| POST | `/ask` | Ask a question about an uploaded paper |
| POST | `/compare` | Compare multiple uploaded papers |

---

## Notes
- Papers are stored in memory while the server is running. Re-upload after a restart.
- PDF text extraction requires the PDF to have selectable text (not scanned images).
- Max file size: 20 MB per paper.
