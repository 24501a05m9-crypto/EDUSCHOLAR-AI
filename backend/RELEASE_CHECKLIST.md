# Backend Release Checklist — EduScholar AI

## Code & Security Controls (Verified in Repo)
- [x] `ENVIRONMENT=production` and `DEBUG=false` enforced by `Settings` validator
- [x] `JWT_SECRET_KEY` >= 32 chars, non-placeholder in production
- [x] `CORS_ORIGINS` explicit `https://` origins (no `"*"` in production)
- [x] `.env` ignored by `.gitignore` and `.dockerignore`; `.env.example` placeholders only
- [x] `/docs`, `/redoc`, and `/openapi.json` disabled in production
- [x] Global error handler & `/api/v1/health` hide internal errors in production
- [x] `SensitiveDataFilter` redacts Bearer tokens, MongoDB URIs, and `gsk_*` Groq keys in logs
- [x] Security headers & CSP middleware (`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, `Permissions-Policy`, `Content-Security-Policy`, `Cache-Control: no-store` on `/auth/*`, `Strict-Transport-Security` on HTTPS)
- [x] MongoDB-backed multi-instance rate limiting on `/auth/login`, `/auth/register`, and `/ai/chat` (HTTP `429` + `Retry-After`)
- [x] Regex search inputs escaped with `re.escape()`; SSRF/XXE/robots/CAPTCHA/CSV-size guards on collectors
- [x] `react-router-dom` upgraded to `7.18.8` (`npm audit` = 0 vulnerabilities)
- [x] `COLLECTION_AUTO_PUBLISH_ENABLED=false` default (manual review before publish & RAG sync)
- [x] `70` OpenAPI operations verified (`60` protected = `401` w/o token, `36` admin = `403` for student)
- [x] Full pytest suite passes against isolated `eduscholar_test_db`

## Owner Pre-Production Configuration Gates (Must Set on Hosting Platform)
- [ ] `ENVIRONMENT=production` and `DEBUG=false`
- [ ] `DATABASE_URL` & `MONGODB_DB_NAME=eduscholar_db` (backend-only secret)
- [ ] `JWT_SECRET_KEY` (cryptographically random >= 32 chars, backend-only secret)
- [ ] `CORS_ORIGINS` & `FRONTEND_BASE_URL` (real HTTPS production domains, no `localhost`)
- [ ] `AI_ENABLED=true`, `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-120b` (backend-only secret)
- [ ] `SMTP_ENABLED=true`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` (backend-only secrets; verify live inbox delivery)
- [ ] `RATE_LIMIT_ENABLED=true` and `RATE_LIMIT_TRUST_PROXY_HEADERS=true` (only behind trusted reverse proxy)
- [ ] `COLLECTION_SCHEDULER_ENABLED=true` (optional; keep `COLLECTION_AUTO_PUBLISH_ENABLED=false`)
- [ ] Frontend build env: `VITE_API_BASE_URL=https://<api-domain>/api/v1` and `VITE_AI_USE_MOCK=false`
- [ ] SPA hosting CSP header (example):
      `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self' https://<api-domain>; frame-ancestors 'none'; base-uri 'self'`
- [ ] Docker image build/run verified on a host with Docker Engine
- [ ] Automated off-cluster encrypted `mongodump` backups scheduled & restore-tested in `eduscholar_restore_check`
- [ ] Populate & verify real scholarships via `/admin/sources` and `/admin/collection` (see `docs/PRODUCTION_SCHOLARSHIP_COLLECTION_RUNBOOK.md`)
- [ ] Plan future migration from `localStorage` JWT storage to `HttpOnly; Secure; SameSite=Lax` cookies + CSRF token
