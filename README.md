# Sahayak Copilot — Real-Time Vernacular Frontline Banking Copilot

Built for **Build with Google Gemini (PS 03: Customer & Frontline Voice Agents)**.

Sahayak Copilot sits quietly on a Tier-2/3 Indian bank teller's tablet or earpiece during live walk-in conversations, listens through branch noise in Marathi-English, Hinglish, and Tanglish via **Gemini Live API**, detects frustration, retrieves English RBI circulars in `<15ms`, executes core-banking actions by voice, and enforces a strict human-in-the-loop Branch Manager gate for financial waivers.

---

## Architecture Highlights

- **Dual-Mode Single Session:**
  - **Silent Co-Listener (~80%):** Uses `Proactive Audio` to remain vocally silent during dialogue while calling `search_bank_policy()` and `push_copilot_card()` silently.
  - **Active Voice-Action (~20%):** Speaks aloud in `<500ms` via `Affective Dialog` when addressed as `"Sahayak"` or toggled on, with instant `AudioWorklet` barge-in queue flushing on `interrupted`.
- **Zero-Wait Sub-50ms Grounding:** In-memory hybrid BM25 + bigram TF-IDF index over 20 RBI circulars and bank SOPs (`backend/app/knowledge/rbi_corpus.json`).
- **Deterministic Risk-Tiered Guardrails (`backend/app/tools/router.py`):**
  - **Tier 1 (Read/UI):** Auto-executed (`get_customer_account`, `search_bank_policy`, `push_copilot_card`).
  - **Tier 2 (Service Write):** `raise_dispute_ticket` validated against customer/UTR schemas with mandatory spoken read-back.
  - **Tier 3 (Human Gate):** Fee waivers, EMI holds, and overrides are **hard-blocked** from AI execution; strictly queued via `escalate_to_branch_manager` into the Branch Manager Approval Tab (protected by backend `branch_manager` RBAC).
- **Security Controls:**
  - Signed `HMAC-SHA256` role-based sessions (`teller` vs `branch_manager`), zero API keys in browser.
  - WebSocket `Origin` validation (CSWSH defense), binary/text frame size caps, and sliding-window HTTP/WS rate limiters.
  - RBI DLP / PII redaction (`backend/app/security/dlp.py`) masking Aadhaar, PAN, mobile numbers, account numbers, and OTP/PIN secrets before writing audit logs.
  - Strict CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and path-traversal protection on SPA static serving.

---

## Quick Start (Local — No GCP Billing Required)

### 1. Configure Environment
```bash
cp .env.example .env
# Optional for live Gemini audio without GCP billing: set GEMINI_API_KEY=<your AI Studio key>
# If GEMINI_API_KEY is left empty, Sandbox Replay mode runs automatically so you can test the full UI, RBI index & SQLite CBS DB.
```

### 2. Run Backend (FastAPI + WebSocket Proxy)
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

### 3. Run Frontend (React + Vite + AudioWorklets)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

---

## Automated Security & Functional Tests
```bash
cd backend
pytest -v
```

---

## Google Cloud Run + Vertex AI Deployment Provision
When your GCP project and billing credits are active:

1. **Via PowerShell (`deploy.ps1`):**
   ```powershell
   .\deploy.ps1 -ProjectId "YOUR_GCP_PROJECT_ID"
   ```
2. **Via Bash (`deploy.sh`):**
   ```bash
   GOOGLE_CLOUD_PROJECT=YOUR_GCP_PROJECT_ID ./deploy.sh
   ```
3. **Or via Cloud Build:** `cloudbuild.yaml` builds the multi-stage non-root Docker image (`Dockerfile`) and deploys to `asia-south1` (Mumbai) with `--session-affinity`, `--min-instances=1`, `--timeout=3600`, `AI_PROVIDER=vertexai`, and `REQUIRE_MANAGER_PIN=true`.

---

## Vercel Deployment Provision (Alternative to GCP Billing)
Includes `vercel.json` (Vercel Services routing `frontend/` Vite + `backend/main.py` FastAPI with `maxDuration: 300` for Fluid Compute WebSockets) and automatic `/tmp/sahayak_cbs.db` SQLite fallback on Vercel:
1. Push this repo to GitHub (`git push -u origin main`).
2. Import the repository in **Vercel -> Add New Project** (or run `npx vercel --prod`).
3. Set Environment Variables in Vercel Project Settings:
   - `APP_ENV=production`
   - `AI_PROVIDER=gemini_api`
   - `GEMINI_API_KEY=<your key>`
   - `SESSION_SECRET=<32-byte hex>`
   - `REQUIRE_MANAGER_PIN=true`
   - `MANAGER_PIN=2580`
*(Note: Vercel Hobby Fluid Compute caps WebSocket connections at 300s per session and resets `/tmp` on cold starts; for multi-hour branch shifts and persistent storage, deploy via Cloud Run + Cloud SQL.)*
