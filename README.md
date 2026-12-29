# GramAI — Multilingual AI Voice Assistant for Rural Citizens & Farmers

GramAI helps rural citizens and farmers access verified Indian government schemes in **Hindi (हिंदी)**, **Gujarati (ગુજરાતી)**, and **English** over **ordinary phone calls** — no smartphone or mobile internet required.

Built with **React + Vite + Tailwind CSS**, **Python + FastAPI**, **Gemini API (`gemini-3.5-flash-lite`)**, **local hybrid RAG (BM25 + char 3-gram TF-IDF)**, **Sarvam AI STT/TTS (`saaras:v4` / `bulbul:v3`)**, optional **BHASHINI ULCA**, and **Exotel AgentStream / Voicebot telephony**.

---

## Verified End-to-End Architecture

```text
Ordinary Phone Call (PSTN)
  -> Exotel ExoPhone (Mumbai cluster: api.in.exotel.com / my.mum1.exotel.com)
  -> Exotel Voicebot Applet (wss://<PUBLIC_HOST>/api/exotel/ws/voicebot/<EXOTEL_WEBHOOK_TOKEN>)
  -> FastAPI Bidirectional WebSocket Bridge (8 kHz / 16 kHz / 24 kHz linear16 mono PCM)
       1. Energy-based VAD + silence detection + echo protection (mark-gated)
       2. Sarvam AI STT (saaras:v4, hi-IN / gu-IN / en-IN)
       3. Shared CallSessionManager (DTMF 1=HI, 2=GU, 3=EN, 0=Repeat)
       4. Hybrid Multilingual RAG (12 verified .gov.in/.nic.in schemes)
       5. Deterministic Rule-Based Eligibility Engine
       6. Gemini API (gemini-3.5-flash-lite) — concise, grounded responses + follow-up questions
       7. Sarvam AI TTS (bulbul:v3, 8 kHz PCM chunks aligned to 320-byte multiples)
  -> Streamed back to caller over Exotel WebSocket

Browser Simulator (Local Only)
  -> React + Vite + Tailwind UI (http://127.0.0.1:5173)
  -> Hands-free Web Speech API (STT/TTS) + DTMF keypad + animated Listening/Thinking/Speaking indicators
  -> Same FastAPI CallSessionManager, RAG, Eligibility Engine, and Gemini API
```

---

## Honest Integration & Security Policy

- **No fabricated government scheme info:** All 12 schemes in `backend/app/data/schemes.json` are sourced from verified official `.gov.in` / `.nic.in` portals (`pmkisan.gov.in`, `pmfby.gov.in`, `myscheme.gov.in`, `pmkmy.gov.in`, `pmkusum.mnre.gov.in`, `soilhealth.dac.gov.in`, `pmjay.gov.in`, `pmayg.nic.in`, `pmuy.gov.in`, `nrega.nic.in`, `enam.gov.in`, `ikhedut.gujarat.gov.in`).
- **Transparent runtime modes (never fake live integrations):**
  - **AI:** `LIVE_GEMINI` when `GEMINI_API_KEY` is set; otherwise `LOCAL_RAG_FALLBACK` (deterministic synthesis grounded strictly in retrieved JSON records).
  - **Telephony Speech:** `LIVE_SARVAM` when `SARVAM_API_KEY` is set (8 kHz/16 kHz PCM STT/TTS in Hindi, Gujarati, English); otherwise `UNCONFIGURED`.
  - **Optional BHASHINI:** `LIVE_BHASHINI` when BHASHINI ULCA keys are set; otherwise `BROWSER_SPEECH_OR_TEXT`.
  - **Telephony:** `LIVE_EXOTEL` when Exotel credentials are set; otherwise `SIMULATOR` (outbound API returns HTTP `503` instead of pretending a call was placed).
- **Security Controls:**
  - All secrets live exclusively in `.env` (gitignored); `.env.example` contains empty placeholders only.
  - **Path-based WebSocket auth** (`EXOTEL_WEBHOOK_TOKEN`) protects `/api/exotel/ws/voicebot/<EXOTEL_WEBHOOK_TOKEN>` because Exotel strips query strings during WebSocket Upgrade in some Voicebot configurations. Query/header auth (`?token=...` / `X-Exotel-Token`) remains supported for compatibility.
  - **Constant-time verification** via `hmac.compare_digest`.
  - **Public tunnel isolation:** Reverse-proxied/ngrok HTTP requests receive `HTTP 403` on all HTTP API and `/docs` routes; only the authenticated Voicebot WebSocket is exposed publicly while direct `localhost` access preserves the browser simulator.
  - **Concurrent WebSocket cap:** Limited to `MAX_CONCURRENT_VOICEBOT_SESSIONS = 5` (excess connections rejected with code `1013`).
  - **Automatic log redaction:** `RedactSecretsFilter` masks path and query tokens (`[REDACTED]`) across `uvicorn` and application logs.

---

## Local Setup

### 1. Environment Variables
Copy `.env.example` to `.env` (never commit `.env`) and fill in your credentials:

```powershell
Copy-Item .env.example .env
```

Generate a strong random `EXOTEL_WEBHOOK_TOKEN`:
```powershell
backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

Key environment variables (all placeholders in `.env.example`):
- `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`
- `SARVAM_API_KEY`, `SARVAM_STT_MODEL=saaras:v4`, `SARVAM_TTS_MODEL=bulbul:v3`, `SARVAM_TTS_SPEAKER=shubh`
- `EXOTEL_API_KEY`, `EXOTEL_API_TOKEN`, `EXOTEL_ACCOUNT_SID`, `EXOTEL_SUBDOMAIN=api.in.exotel.com`, `EXOTEL_FLOW_BASE_URL=https://my.mum1.exotel.com`, `EXOTEL_EXOPHONE`, `EXOTEL_FLOW_APP_ID`, `EXOTEL_WEBHOOK_TOKEN`, `EXOTEL_DEFAULT_LANGUAGE=hi`, `EXOTEL_WS_SAMPLE_RATE=8000`, `PUBLIC_WEBHOOK_BASE_URL`
- Optional: `BHASHINI_USER_ID`, `BHASHINI_ULCA_API_KEY`, `BHASHINI_INFERENCE_API_KEY`

### 2. Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```
- Local API Docs: `http://127.0.0.1:8000/docs`
- Local Health & Mode Status: `http://127.0.0.1:8000/api/health`

*(All automated tests are isolated from real `.env` credentials via `backend/tests/conftest.py` so `pytest` never makes real calls or consumes API credits.)*

### 3. Frontend (React + Vite + Tailwind)
```powershell
cd frontend
npm install
npm run dev
```
- Local UI: `http://127.0.0.1:5173/`
- Production build: `npm run build`

---

## Cloud Deployment (Render Free + Vercel Free)

### Backend — Render Free (`render.yaml`)
1. Connect this GitHub repository to Render as a **Blueprint** (uses [render.yaml](render.yaml)) or Web Service:
   - **Root Directory:** `backend`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (single worker — required for in-memory session state)
   - **Health Check Path:** `/api/health`
2. Set environment variables in Render (never commit secrets):
   - `TUNNEL_ONLY_WS=false` (enables the explicit public HTTP allowlist; local default remains `true` for strict ngrok isolation)
   - `ALLOW_PUBLIC_DEMO_CALLS=false` (kept disabled initially until cloud smoke tests and usage limits are verified; set `true` later to enable the rate-limited `/api/call/*` browser simulator)
   - `CORS_ORIGINS=https://<your-vercel-app>.vercel.app` (exact origin, comma-separated, no trailing slash)
   - `PUBLIC_WEBHOOK_BASE_URL=https://<your-render-service>.onrender.com`
   - Optional AI/voice/telephony secrets: `GEMINI_API_KEY`, `SARVAM_API_KEY`, `EXOTEL_API_KEY`, `EXOTEL_API_TOKEN`, `EXOTEL_ACCOUNT_SID`, `EXOTEL_EXOPHONE`, `EXOTEL_FLOW_APP_ID`, `EXOTEL_WEBHOOK_TOKEN`, `BHASHINI_*`.
3. **Security posture in cloud mode:**
   - Public HTTP allowlist serves `/`, `/api/health`, `/api/schemes`, `/api/schemes/{id}`, `/api/search`, `/api/eligibility`, status endpoints, token-protected Exotel webhooks (`/api/exotel/passthru`, `/api/exotel/gather`), and (when `ALLOW_PUBLIC_DEMO_CALLS=true`) rate-limited `/api/call/*`.
   - `/api/exotel/outbound`, `/api/voice/asr`, `/api/voice/tts`, `/api/voice/sarvam/*`, `/api/voice/translate`, `/docs`, `/redoc`, and `/openapi.json` remain blocked (`403`) remotely.
   - Server-side protections enforce request body size limits (`413`), per-IP rate limits (`429`), max concurrent sessions (`200`), max turns per session (`30`), and session TTL (`1800s`).
   - Exotel Voicebot WebSocket remains available over `wss://<your-render-service>.onrender.com/api/exotel/ws/voicebot/<EXOTEL_WEBHOOK_TOKEN>` with constant-time auth and automatic log redaction.
   - CORS / `Origin` headers are never treated as authentication.

> **Note:** Render Free sleeps after ~15 minutes of inactivity (~30–60s cold start), and in-memory call sessions reset on restart/redeploy.

### Frontend — Vercel Free
1. Import the same GitHub repository in Vercel:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
2. Set `VITE_API_BASE_URL=https://<your-render-service>.onrender.com` (no trailing slash). Never put backend API keys or `EXOTEL_WEBHOOK_TOKEN` in any `VITE_*` variable.
3. Update `CORS_ORIGINS` on Render with the final Vercel production URL and redeploy if needed.

---

## Exotel Voicebot Integration Setup (Path-Based Auth)

1. Start FastAPI on port `8000`.
2. Start an HTTPS tunnel (e.g., `ngrok http 8000`) and copy your public HTTPS URL into `PUBLIC_WEBHOOK_BASE_URL` in `.env`.
3. Restart FastAPI so it loads the updated `.env`.
4. In **Exotel Flow Builder**, configure the **Voicebot Applet** URL using the path-based token format (followed by Hangup):
   ```text
   wss://<YOUR_PUBLIC_HTTPS_HOST>/api/exotel/ws/voicebot/<YOUR_EXOTEL_WEBHOOK_TOKEN>
   ```
   *(Never commit, share, or screenshot the filled token URL.)*
5. **Default audio format:** `8000 Hz`, 16-bit little-endian mono linear PCM (`slin`), base64-encoded. Automatically adapts if Exotel negotiates `16000 Hz` or `24000 Hz` via `start.media_format.sample_rate`.
6. **DTMF controls during a live call:** `1` = Hindi, `2` = Gujarati, `3` = English, `0` = Repeat last spoken answer.

### Voicebot Verification Endpoints
- `WebSocket /api/exotel/ws/voicebot/{path_token}` (primary — recommended for Exotel)
- `WebSocket /api/exotel/ws/voicebot` (backward-compatible query/header auth)
- `GET/POST /api/exotel/passthru`, `GET/POST /api/exotel/gather` (token-protected webhooks)
- `POST /api/exotel/outbound` (local or token-protected; returns `503` when unconfigured)
- `GET /api/voice/sarvam/status`, `POST /api/voice/sarvam/stt`, `POST /api/voice/sarvam/tts`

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
│   │   ├── main.py                        # FastAPI app, CORS, tunnel guard, log redaction
│   │   ├── config.py                      # Environment-based Pydantic settings
│   │   ├── security.py                    # Token auth, proxy guard, secret log redaction
│   │   ├── models.py                      # Request/response & domain schemas
│   │   ├── data/schemes.json              # 12 verified official schemes (en/hi/gu)
│   │   ├── services/
│   │   │   ├── knowledge_base.py          # Loader + validator for schemes.json
│   │   │   ├── rag_engine.py              # Hybrid BM25 + char 3-gram TF-IDF retriever
│   │   │   ├── eligibility_engine.py      # Deterministic rule-based eligibility engine
│   │   │   ├── gemini_service.py          # Grounded Gemini adapter + fallback
│   │   │   ├── sarvam_service.py          # Sarvam AI STT/TTS + 8/16 kHz PCM helpers
│   │   │   ├── voice_service.py           # Optional BHASHINI ULCA pipeline adapter
│   │   │   ├── exotel_service.py          # Exotel REST, Mumbai Flow URL & token verification
│   │   │   ├── voicebot_bridge.py         # Bidirectional Exotel Voicebot WS bridge (VAD/echo guard)
│   │   │   └── call_manager.py            # Shared multilingual call state machine
│   │   └── routers/
│   │       ├── schemes.py
│   │       ├── call.py
│   │       ├── voice.py
│   │       └── exotel.py
│   └── tests/
│       ├── conftest.py                    # Autouse isolation from real .env credentials
│       ├── test_kb_and_rag.py
│       ├── test_eligibility.py
│       ├── test_call_and_api.py
│       ├── test_exotel_voice.py
│       ├── test_exotel_voicebot_ws.py
│       ├── test_sarvam_service.py
│       ├── test_security_guards.py
│       └── test_voice_ux_prompts.py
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
