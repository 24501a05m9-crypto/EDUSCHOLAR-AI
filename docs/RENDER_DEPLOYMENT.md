# Render Deployment Guide — EduScholar AI

> Reference guide for deploying **EduScholar AI** to Render. Do **not** commit real secrets, `.env` files, virtual environments, or fabricated service URLs.

---

## 1. Prerequisites & Pre-Deployment Safety

- **Repository cleanliness:** Initialize a Git repository (if not already done) and confirm `.gitignore` blocks `.env`, `.env.*` (except `.env.example`), `.venv/`, `node_modules/`, `__pycache__/`, `dist/`, `*.log`, and `*.zip`.
- **Credential rotation warning:** Earlier manual desktop ZIP archives (`SCHOLARSHIP-PROJECT9GEN-AI).zip` and `SCHOLARSHIP-PROJECT9GEN-AI) (2).zip`) contained `backend/.env` (and `frontend/.env`). **Delete or replace those archives and rotate `DATABASE_URL` credentials, `JWT_SECRET_KEY`, `GROQ_API_KEY`, and any SMTP credentials** before deploying to production.
- **Clean archive packaging:** When sharing or archiving source code outside Git, run:
  ```bash
  python scripts/package_deploy.py --output deploy_clean.zip
  ```
- **Encoding hygiene:** Keep `backend/requirements.txt` and `.env` files encoded in **UTF-8 without BOM** (Linux `pip` fails on UTF-16 LE).
- **MongoDB Atlas:** Confirm `eduscholar_db` exists and configure Network Access appropriately for Render outbound IPs (prefer Render static outbound IPs on paid plans if restricting Atlas allowlists; avoid leaving database credentials in source files).

---

## 2. Backend Deployment (FastAPI Web Service)

- **Service type:** Web Service (`runtime: python`)
- **Root directory:** `backend`
- **Python version:** `3.12` (pinned via `backend/.python-version` and `PYTHON_VERSION=3.12.0` in `render.yaml`)
- **Build command:**
  ```bash
  pip install --upgrade pip && pip install -r requirements.txt
  ```
- **Start command:**
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```
- **Health check path:** `/api/v1/health` (verifies MongoDB Atlas connectivity; returns `200` when connected, `503` when unreachable).
- **Docker note:** `backend/Dockerfile` runs on port `8000` by default for local container testing; if deploying via Docker on Render, override the command to bind `--port $PORT` (or set `PORT=8000`).

---

## 3. Frontend Deployment (React + Vite Static Site)

- **Service type:** Static Site (`runtime: static`)
- **Root directory:** `frontend`
- **Build command:**
  ```bash
  npm ci && npm run build
  ```
- **Publish directory:** `dist`
- **SPA routing rewrite:** Included in both `render.yaml` (`routes: [{ type: rewrite, source: /*, destination: /index.html }]`) and `frontend/public/_redirects` (`/* /index.html 200`) so deep links like `/student/ai-assistant`, `/admin/collection`, and `/scholarships/<id>` reload without 404 errors.

---

## 4. Environment Variables

### Backend (set in Render Dashboard; never commit values)

| Variable | Example / Default | Required | Notes |
| --- | --- | --- | --- |
| `PYTHON_VERSION` | `3.12.0` | Yes | Matches `backend/.python-version` |
| `ENVIRONMENT` | `production` | Yes | Enables strict startup validation & disables `/docs`, `/redoc`, `/openapi.json` |
| `DEBUG` | `false` | Yes | Startup fails if `true` when `ENVIRONMENT=production` |
| `LOG_LEVEL` | `INFO` | No | Standard Python logging level |
| `API_V1_PREFIX` | `/api/v1` | Yes | Must match frontend `VITE_API_BASE_URL` |
| `DATABASE_URL` | `<mongodb+srv-uri>` | Yes | Secret (`sync: false`) |
| `MONGODB_DB_NAME` | `eduscholar_db` | Yes | Never point production at `eduscholar_test_db` |
| `JWT_SECRET_KEY` | `<random-32+-chars>` | Yes | Secret; startup rejects placeholders or `< 32` chars in production |
| `JWT_ALGORITHM` | `HS256` | No | Default `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | No | Positive integer |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | No | Positive integer |
| `CORS_ORIGINS` | `["https://<your-frontend>.onrender.com"]` | Yes | **JSON array** of explicit origins; startup rejects `*` or empty list in production |
| `FRONTEND_BASE_URL` | `https://<your-frontend>.onrender.com` | Yes | Used for links in notification emails |
| `TIMEZONE` | `Asia/Kolkata` | No | Used for deadline reminder scheduling |
| `RATE_LIMIT_ENABLED` | `true` | No | MongoDB-backed multi-instance-safe limiter |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | No | Positive integer |
| `RATE_LIMIT_LOGIN_MAX` | `10` | No | Max attempts per window |
| `RATE_LIMIT_REGISTER_MAX` | `5` | No | Max attempts per window |
| `RATE_LIMIT_AI_CHAT_MAX` | `20` | No | Max requests per window |
| `RATE_LIMIT_TRUST_PROXY_HEADERS` | `true` on Render | No | Only enable behind a trusted reverse proxy |
| `SMTP_ENABLED` | `false` | No | Set `true` only after configuring `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`, `SMTP_USE_TLS`/`SMTP_USE_SSL` |
| `NOTIFICATION_SCHEDULER_ENABLED` | `true` | No | Uses a MongoDB scheduler lock; see Section 7 |
| `NOTIFICATION_SCHEDULER_INTERVAL_SECONDS` | `60` | No | Scheduler tick interval |
| `COLLECTION_SCHEDULER_ENABLED` | `false` | No | Keep `false` until official sources are verified and tested |
| `COLLECTION_AUTO_PUBLISH_ENABLED` | `false` | No | Keep `false` so unverified records enter admin review |
| `AI_ENABLED` | `false` | No | Set `true` only after configuring `GROQ_API_KEY` |
| `GROQ_API_KEY` | `<groq-api-key>` | If `AI_ENABLED=true` | Secret (`sync: false`); **backend only** |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | No | Must be `https://` in production |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | If `AI_ENABLED=true` | Must match an active Groq model |
| `AI_TIMEOUT_SECONDS` | `25` | No | Positive float |
| `AI_MAX_TOKENS` | `800` | No | Positive integer |

### Frontend (Build-Time Variables in Render Dashboard)

| Variable | Example / Default | Required | Notes |
| --- | --- | --- | --- |
| `VITE_API_BASE_URL` | `https://<your-backend>.onrender.com/api/v1` | Yes | Production builds require this variable and never fall back to `localhost` |
| `VITE_AI_USE_MOCK` | `false` | Yes | Must stay `false` in production (production code also disables mock mode) |

> **Never** place `GROQ_API_KEY`, `DATABASE_URL`, `JWT_SECRET_KEY`, or SMTP passwords in frontend environment variables.

---

## 5. CORS & MongoDB Atlas Setup

1. Deploy the **backend** first and copy its actual Render HTTPS URL.
2. Deploy the **frontend** with `VITE_API_BASE_URL=https://<actual-backend-url>/api/v1` and `VITE_AI_USE_MOCK=false`.
3. Update the backend's `CORS_ORIGINS` to a valid JSON array containing your exact frontend origin(s), e.g.:
   ```json
   ["https://<actual-frontend-url>.onrender.com"]
   ```
   (No trailing slash, no wildcard `*`.)
4. Update `FRONTEND_BASE_URL` to `https://<actual-frontend-url>.onrender.com`.
5. Trigger a manual redeploy of the backend so updated `CORS_ORIGINS` take effect.

---

## 6. Blueprint Usage (`render.yaml`)

`render.yaml` at the project root defines both services (`eduscholar-ai-backend` and `eduscholar-ai-frontend`) with `autoDeploy: false` and `sync: false` for all secrets and cross-service URLs. You can create services via Render Blueprint or manually copy the settings above.

---

## 7. Scheduler, Cold Starts & Operational Notes

- **Render Free Tier sleep:** Free web services spin down after inactivity, which pauses the in-process `notification_scheduler_loop` until the next HTTP request arrives. Use an always-on instance (or external scheduler/Render Cron Job) if continuous deadline reminder checks or scheduled collection runs are required.
- **Multi-instance safety:** Rate limiting (`rate_limits`) and scheduler leadership (`scheduler_locks`) are backed by MongoDB collections.
- **Collection safety:** Keep `COLLECTION_AUTO_PUBLISH_ENABLED=false` so uncertain extracted scholarships always enter the admin review queue and never overwrite verified records.
- **Initial admin account:** Create the first admin securely via an isolated environment/script (e.g., `backend/create_admin.py` pointed at your target environment without committing passwords) — public registration always creates `STUDENT` accounts.

---

## 8. Post-Deployment Smoke Checklist

1. `GET https://<backend>/api/v1/health` returns `200` with `"database": "connected"`.
2. `GET https://<backend>/docs` returns `404` when `ENVIRONMENT=production`.
3. Browser loads `https://<frontend>/`, `/scholarships`, `/student/ai-assistant` (after student login), and `/admin/collection` (after admin login) without CORS or console errors.
4. Refreshing a nested route (e.g. `/scholarships/<id>`) serves the SPA cleanly (HTTP `200`, not `404`).
5. Confirm `OPTIONS` preflight requests from your exact frontend origin return matching `Access-Control-Allow-Origin`.
6. Verify student login, profile update, scholarship search (`Category`, `State`, `Source URL`), **Apply Now** external link (`application_url`), AI chat (if `AI_ENABLED=true`), and RBAC (`403` for student hitting admin APIs).
7. Verify production database (`eduscholar_db`) contains only verified, manually approved scholarships — never unverified test records.
8. Configure MongoDB Atlas automated backups per `backend/BACKUP_AND_RECOVERY.md`.

---

## 9. Troubleshooting

| Symptom | Likely Cause & Fix |
| --- | --- |
| `pip install -r requirements.txt` encoding error | Ensure `backend/requirements.txt` is UTF-8 without BOM (never UTF-16). |
| Backend exits immediately on startup | Check Render logs for `Settings` validation failure: `DEBUG=false`, `JWT_SECRET_KEY >= 32` non-placeholder chars, explicit JSON array `CORS_ORIGINS`, valid `DATABASE_URL`, and valid `GROQ_API_KEY` if `AI_ENABLED=true`. |
| Browser CORS error | Verify `CORS_ORIGINS` is a JSON array matching exact scheme + host with **no trailing slash**. |
| Frontend requests fail or log missing `VITE_API_BASE_URL` | Set `VITE_API_BASE_URL` in Render Static Site env vars and trigger a **rebuild** (Vite bakes `VITE_*` at build time). |
| 404 on page refresh of `/student/dashboard` | Confirm `render.yaml` SPA rewrite rule or `frontend/public/_redirects` is active. |
| Health check returns `503` | Verify `DATABASE_URL`, Atlas credentials, and Atlas Network Access allowlist. |
