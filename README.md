# The Invoice That Almost Got Paid

A City Council Accounts Payable web application built for the **Vector** recruitment challenge. It enables council staff to upload PDF or image invoices, extract structured data via **PyMuPDF + Tesseract OCR + Gemini API**, run deterministic fraud and arithmetic checks, edit extracted values with instant re-validation, and complete an audited human approval workflow.

---

## Key Features

- **Document Ingestion & OCR**
  - Accepts PDF, PNG, JPG, JPEG, WebP, and TIFF files (size-capped, extension + MIME + magic-byte validated, stored under UUID filenames).
  - **PyMuPDF** extracts embedded text and renders 200 DPI page previews for side-by-side human review.
  - **Tesseract OCR** (with Pillow grayscale/autocontrast/sharpening preprocessing) runs automatically on scanned PDFs and image invoices.
- **Structured AI Extraction (Gemini API)**
  - Uses the official Gemini REST API (`generateContent`) with `responseMimeType: "application/json"` and strict OpenAPI `responseSchema`.
  - Multimodal: sends both rendered invoice page image(s) and extracted OCR/PDF text so Gemini cross-checks layout, stamps, handwritten notes, and tables.
  - Sends the API key strictly via the `x-goog-api-key` HTTP header (never in URL query strings or browser code).
- **Strict AI vs. Fallback Transparency**
  - **Zero fake AI outputs.** When `GEMINI_API_KEY` is not set or the API call fails, the backend optionally runs a deterministic regex/layout parser over real extracted text and explicitly flags the record with `is_ai_extracted = false`, `extraction_method = "heuristic_fallback"`, and a prominent warning banner in the UI.
- **Deterministic Validation Engine (`decimal.Decimal`)**
  - **Missing-field detection:** vendor name, invoice number, invoice date, due date, line items, subtotal, tax amount, total amount, and optional line-item quantity/unit price notices.
  - **Arithmetic validation:** line item `qty × unit_price == line_total`, sum of lines `== subtotal`, and `subtotal + tax == total` (tolerance `0.02`), plus negative/zero checks.
  - **4-tier duplicate detection:**
    1. Exact binary duplicate (`SHA-256` file hash)
    2. Exact normalized `(vendor_name, invoice_number)` match
    3. Near-duplicate invoice number (leading-zero stripping / 1-character edit distance)
    4. Suspected repeat billing (same vendor + same total amount within 30 days)
  - **Date & anomaly screening:** due date before invoice date, stale/future dates, bank-detail change notices, and urgent wire language.
- **Side-by-Side Human Review & Approval**
  - Zoomable multi-page document viewer next to editable fields and line items.
  - Saving edits immediately re-runs validations and records a field-level diff in SQLite.
  - Explicit decisions: **Approve**, **Hold / Query**, **Flag Duplicate**, or **Reject**, attributed to reviewer name and notes.
- **Processing History & Audit Trail**
  - Every upload, OCR run, Gemini call (model, latency, status, sanitized errors), fallback run, manual edit, and approval decision is persisted in SQLite (`WAL` mode, foreign keys enforced).

---

## Tech Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, React Router, Lucide Icons
- **Backend:** Python 3.9+, FastAPI, Pydantic v2, `httpx`
- **Database:** SQLite (`PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`)
- **Document & AI Pipeline:** PyMuPDF (`fitz`), Pillow, Tesseract OCR (`pytesseract`), Gemini REST API

---

## Architecture Overview

```text
smartdocs/
├── backend/
│   ├── app/
│   │   ├── config.py              # Secure .env settings & secret redaction helper
│   │   ├── database.py            # SQLite schema & WAL connection manager
│   │   ├── schemas.py             # Pydantic v2 API contracts
│   │   ├── repositories/          # Parameterized SQLite queries
│   │   ├── routes/                # health/system + invoice workflow endpoints
│   │   └── services/              # file_service, ocr_service, gemini_service,
│   │                              # fallback_parser, validator, pipeline
│   ├── tests/                     # pytest unit & end-to-end API tests
│   ├── requirements.txt
│   └── .env.example
├── frontend/                      # React + Vite + Tailwind CSS app
├── sample_invoices/               # Reproducible PDF/PNG test fixture generator
└── start.ps1                      # One-command Windows dev launcher
```

---

## Setup & Running Locally

### 1. Prerequisites
- Python 3.9+ (venv already created at `backend/.venv` when built here)
- Node.js LTS (v18+)
- Tesseract OCR (`tesseract.exe` auto-detected on Windows)

### 2. Configure Secure API Key Management
Copy the template and add your real Gemini API key **only in `backend/.env`** (gitignored):

```powershell
Copy-Item backend\.env.example backend\.env
```

Edit `backend/.env`:
```env
GEMINI_API_KEY=your_real_gemini_api_key_here
GEMINI_MODEL=gemini-flash-latest
ENABLE_HEURISTIC_FALLBACK=true
```

Security guarantees:
- `GEMINI_API_KEY` is never returned by any API endpoint or shipped to the browser.
- Sent via HTTP `x-goog-api-key` header (not in URL query strings).
- Error messages pass through `redact_secret()` before logging, persistence, or returning HTTP errors.
- Use the sidebar **Test Gemini Connection** button to verify connectivity safely.

### 3. Install Dependencies (if setting up fresh)
```powershell
# Backend
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# Frontend
cd frontend
npm install
```

### 4. Generate Sample Invoice Files
```powershell
backend\.venv\Scripts\python.exe sample_invoices\generate_samples.py
```
This creates 5 real uploadable files in `sample_invoices/`:
1. `01_clean_parks_maintenance.pdf` — valid, clean invoice
2. `02_math_error_roadworks.pdf` — deliberate line-item & total arithmetic error
3. `03_duplicate_parks_maintenance.pdf` — different file hash, same vendor & invoice number as #1
4. `04_missing_fields_and_bank_change.pdf` — missing invoice # / due date + urgent bank-change wording
5. `05_scanned_streetlights.png` — raster image exercising Pillow + Tesseract OCR

### 5. Run the Application
```powershell
.\start.ps1
```
Or run backend and frontend in separate terminals:
```powershell
# Terminal 1 (Backend)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# Terminal 2 (Frontend)
cd frontend
npm run dev
```

- Web UI: `http://localhost:5173`
- FastAPI Interactive Docs: `http://127.0.0.1:8000/docs`

---

## Testing

```powershell
# Backend unit & end-to-end API tests (uses isolated temporary SQLite DB)
backend\.venv\Scripts\python.exe -m pytest backend\tests -v

# Frontend TypeScript check & production build
cd frontend
npm run build
```

---

## Main API Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness check |
| `GET` | `/api/system/status` | DB, PyMuPDF, Tesseract, and Gemini config status (no secrets) |
| `POST` | `/api/system/test-gemini` | Live Gemini API key connectivity probe |
| `GET` | `/api/dashboard` | KPIs, risk distribution, AI vs. fallback counts, recent invoices |
| `GET` | `/api/invoices` | Search/filter invoice queue |
| `POST` | `/api/invoices/upload` | Validate, OCR, extract, validate math/duplicates, persist |
| `GET` | `/api/invoices/{id}` | Full detail, line items, issues, runs, audit events |
| `GET` | `/api/invoices/{id}/file` | Original uploaded PDF/image |
| `GET` | `/api/invoices/{id}/preview/{page}` | Rendered PNG page preview |
| `PUT` | `/api/invoices/{id}` | Save edited fields/line items, re-validate, audit diff |
| `POST` | `/api/invoices/{id}/decision` | Approve / Hold / Flag Duplicate / Reject |
| `POST` | `/api/invoices/{id}/reextract` | Re-run OCR + extraction (e.g. after setting Gemini key) |
| `DELETE` | `/api/invoices/{id}` | Delete invoice record and stored files |
| `GET` | `/api/history` | Global processing runs and human audit trail |
