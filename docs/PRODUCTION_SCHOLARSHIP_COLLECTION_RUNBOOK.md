# EduScholar AI — Production Scholarship Collection Runbook

> **Coverage Reality Check:** Only **National Scholarship Portal (NSP) — All Scholarships** (`https://scholarships.gov.in/All-Scholarships`) has been verified for automated public extraction (`PERMITTED_WEBSITE_MONITORING`).
> Do **not** claim automated India-wide coverage. State portals, universities, foundations, corporate schemes, `myScheme`, `UGC`, `AICTE` (direct), and `data.gov.in` (`robots.txt: Disallow: /`) must remain **manual or admin-assisted CSV imports** until individually verified and implemented.

---

## 1. Register Official Scholarship Sources
1. Sign in as an `ADMIN` and open **`/admin/sources`**.
2. Click **Add Source** and enter:
   - Official source name & organization/ministry
   - Exact official HTTPS URL (no embedded credentials, no secrets/API keys)
   - Category (`CENTRAL_GOVERNMENT`, `STATE_GOVERNMENT`, `UNIVERSITY`, `PRIVATE_FOUNDATION`, `CORPORATE`, `OTHER`)
   - Collection method:
     - `PERMITTED_WEBSITE_MONITORING` for NSP (`https://scholarships.gov.in/All-Scholarships`)
     - `OFFICIAL_API` or `RSS` only when an official feed/API endpoint exists
     - `MANUAL_IMPORT` for all portals without verified automated access
   - Leave new sources as **`UNVERIFIED`** until an admin personally confirms the live official URL.
   - Keep `auto_collect_enabled` unchecked until manual test runs succeed cleanly.

## 2. Trigger Collection (or CSV Import)
- Open **`/admin/collection` → Manual Run & CSV Import**:
  - Click **Run Now** beside an active automated source (or **Run All Active Collectors**).
  - For manual/non-automated sources, upload a **UTF-8 CSV** (max **2 MB**, **500 rows**) with headers such as:
    `title, provider, description, amount, category, education_level, state, official_url, application_deadline, required_documents`
- Keep `COLLECTION_AUTO_PUBLISH_ENABLED=false` in production so **every** collected/CSV record enters the review queue first.

## 3. Inspect Extracted Records
- Open **`/admin/collection` → Review Queue** (`PENDING_REVIEW`).
- Click **Review** on any staged entry and check:
  - Official evidence link (`Open Official Evidence`)
  - Extracted fields (missing amounts, deadlines, or rules remain empty — **never fabricated**)
  - Yellow `Validation notes` banner listing missing/expired fields

## 4. Resolve Duplicate or Conflicting Records
- Identical records already in `scholarships` are skipped automatically during collection.
- Pending duplicates update in place without creating duplicate queue rows (`unique_pending_review_dedupe_key`).
- If an already-`VERIFIED` scholarship has a differing amount or deadline in a newer fetch, the pipeline flags **`UPDATE_CONFLICT`** and displays **Existing Matched Record** inside the review modal — it **never overwrites** verified records automatically.
- Verify the conflict against the official PDF/portal before approving updates or rejecting false diffs.

## 5. Approve, Reject, or Correct Records
- Fill/correct missing required fields from the official source PDF/page (`title`, `provider`, `description`, `amount`, `application_deadline`, `official_url`).
- Check **Publish immediately and sync to RAG knowledge base** only when every detail has been confirmed.
- Click **Approve & Verify** (records an `audit_logs` entry and sets `verification_status="VERIFIED"` and `last_verified_at`).
- For inaccurate, expired, or unverifiable entries, enter a **Rejection Reason** and click **Reject**.

## 6. How Verified Records Propagate
Once approved & published (backed by a `VERIFIED` source):
- **Public Search & Catalog:** Immediately visible on `/scholarships` and `/api/v1/scholarships/search`.
- **Eligibility Engine:** Evaluated dynamically against student profiles on `/student/eligibility`.
- **AI Recommendations:** Catalog fingerprint changes automatically invalidate stale per-student caches on the next `GET /api/v1/ai/recommendations`.
- **RAG & Chatbot:** `rag_sync_service.py` ingests/updates canonical `SCHOLARSHIP`, `REQUIRED_DOCUMENTS`, and `APPLICATION_INSTRUCTION` chunks in `ai_knowledge_documents` (unpublishing, archiving, expiring, deleting, or downgrading the source deactivates those chunks).
- **Notifications:** `notify_students_for_published_scholarship()` notifies matching/incomplete active students (skipping ineligible students) when SMTP/in-app preferences permit.

## 7. Monitor Failures, History & Expiry
- Check **`/admin/collection` → Collection History** regularly for `FAILED`, `PARTIAL`, or `SKIPPED` runs (`robots.txt` blocks, CAPTCHA gates, HTTP 401/403/429, timeouts).
- Check the **Sources With Failures** KPI card; deactivate broken sources or switch them to `MANUAL_IMPORT`.
- Click **Archive Expired** (or enable the unified scheduler with `COLLECTION_SCHEDULER_ENABLED=true`) to auto-archive past-deadline scholarships in `Asia/Kolkata` and deactivate stale RAG chunks.

## 8. Anti-Fabrication Checklist (Mandatory)
- [ ] Every published rupee amount matches the official guideline PDF/notice.
- [ ] Every deadline is confirmed against the current academic cycle.
- [ ] Every `official_url` points to an official provider/government domain (`https://`).
- [ ] No AI-generated summary is marked `VERIFIED` without human review against official evidence.
- [ ] Unverified or under-review records are never published or ingested into RAG.
