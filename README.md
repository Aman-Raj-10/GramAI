# GramAI — Multilingual AI Voice Assistant for Rural Citizens & Farmers

GramAI helps rural citizens and farmers access verified Indian government schemes in **Hindi (हिंदी)**, **Gujarati (ગુજરાતી)**, and **English** over **ordinary phone calls** — no smartphone or mobile internet required.

Built with **React + Vite + Tailwind CSS**, **Python + FastAPI**, **Gemini API**, **local hybrid RAG (BM25 + char 3-gram TF-IDF)**, **BHASHINI ULCA speech pipeline**, and **Exotel telephony**.

---

## Honest Integration & Data Policy

- **No fabricated government scheme info:** All 12 schemes in `backend/app/data/schemes.json` are sourced from verified official `.gov.in` / `.nic.in` portals (`pmkisan.gov.in`, `pmfby.gov.in`, `myscheme.gov.in`, `pmkmy.gov.in`, `pmkusum.mnre.gov.in`, `soilhealth.dac.gov.in`, `pmjay.gov.in`, `pmayg.nic.in`, `pmuy.gov.in`, `nrega.nic.in`, `enam.gov.in`, `ikhedut.gujarat.gov.in`).
- **Transparent runtime modes (never fake live integrations):**
  - **AI:** `LIVE_GEMINI` when `GEMINI_API_KEY` is set; otherwise `LOCAL_RAG_FALLBACK` (deterministic synthesis grounded strictly in retrieved JSON records).
  - **Voice:** `LIVE_BHASHINI` when BHASHINI ULCA keys are set; otherwise `BROWSER_SPEECH_OR_TEXT` (browser Web Speech API in the simulator; zero fake server audio bytes).
  - **Telephony:** `LIVE_EXOTEL` when Exotel credentials are set; otherwise `SIMULATOR` (real outbound call endpoint returns HTTP `503` instead of pretending a call was placed).
- **Secrets strictly in environment variables:** Copy `.env.example` to `.env` (gitignored).

---

## Quick Start

### 1. Environment Variables
```powershell
Copy-Item .env.example .env
# Optionally fill GEMINI_API_KEY, BHASHINI_*, EXOTEL_* keys
```

### 2. Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
API Docs: `http://127.0.0.1:8000/docs`  
Health & Mode Status: `http://127.0.0.1:8000/api/health`

### 3. Frontend (React + Vite + Tailwind)
```powershell
cd frontend
npm install
npm run dev
```
Open: `http://localhost:5173`

---

## Core Features
1. **Multilingual Voice Conversations (HI / GU / EN):** DTMF shortcuts (`1` Hindi, `2` Gujarati, `3` English, `0` Repeat) + auto script detection.
2. **Government Scheme Recommendations:** Hybrid multilingual RAG (Okapi BM25 + character 3-gram TF-IDF cosine similarity) over 12 verified schemes.
3. **Rule-Based Eligibility Screening:** Deterministic Python rule engine returning `eligible`, `likely_eligible`, `needs_info`, or `not_eligible` with exact matched/failed rules and missing fields.
4. **Required Documents & Application Guidance:** Interactive checklists + step-by-step application instructions inside every scheme modal.
5. **Official Source References:** Every card and assistant reply links to official `.gov.in` / `.nic.in` portals and helpline numbers.
6. **Interactive Phone Call Simulator:** Handset UI with call timer, voice pulse, DTMF keypad, live microphone input, auto-spoken replies, and extracted caller profile.
7. **Real Exotel Telephony Integration:**
   - `GET/POST /api/exotel/passthru` (Voicebot/Passthru webhook)
   - `GET/POST /api/exotel/gather` (DTMF + speech turn callback)
   - `POST /api/exotel/outbound` (places a real outbound call via Exotel REST API when credentials are set; returns `503` in Simulator mode)
   - Expose locally via `ngrok http 8000` and set `PUBLIC_WEBHOOK_BASE_URL` in `.env`.

---

## Project Structure
```text
GramAI/
├── .env.example
├── .gitignore
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── models.py
│   │   ├── data/schemes.json
│   │   ├── services/
│   │   │   ├── knowledge_base.py
│   │   │   ├── rag_engine.py
│   │   │   ├── eligibility_engine.py
│   │   │   ├── gemini_service.py
│   │   │   ├── voice_service.py
│   │   │   ├── exotel_service.py
│   │   │   └── call_manager.py
│   │   └── routers/
│   │       ├── schemes.py
│   │       ├── call.py
│   │       ├── voice.py
│   │       └── exotel.py
│   └── tests/
│       ├── test_kb_and_rag.py
│       ├── test_eligibility.py
│       ├── test_call_and_api.py
│       └── test_exotel_voice.py
└── frontend/
    ├── package.json
    ├── vite.config.js
    ├── index.html
    └── src/
        ├── main.jsx
        ├── index.css
        ├── App.jsx
        ├── lib/ (api.js, i18n.js, speech.js)
        └── components/
            ├── Header.jsx
            ├── CallSimulator.jsx
            ├── EligibilityWizard.jsx
            ├── SchemeExplorer.jsx
            ├── SchemeDetailModal.jsx
            └── IntegrationStatus.jsx
```
