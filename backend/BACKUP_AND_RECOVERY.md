# MongoDB Atlas Backup and Recovery Guide — EduScholar AI

Target database: `eduscholar_db` (Atlas cluster configured via `DATABASE_URL` and `MONGODB_DB_NAME` in `backend/.env`; **never** commit credentials or paste connection strings into logs/docs).

## 1. Automated Atlas Backups, Frequency & Retention
- **Recommended frequency:** Daily logical snapshots (or Atlas Cloud Backup continuous/daily snapshots on M10+).
- **Recommended retention:** 7 daily backups, 4 weekly backups, and 3 monthly backups (adjust for institutional policy).
- **Storage:** Store encrypted off-cluster dumps in private object storage (not inside Git or public cloud folders).
- **M0 Free Tier note:** Atlas Cloud Backup is unavailable on M0 clusters; schedule automated `mongodump` runs from a secured server/CI runner with encrypted storage.

## 2. Manual Logical Backup (`mongodump`)
Requires **MongoDB Database Tools** (`mongodump` and `mongorestore`). Export `$env:MONGODB_URI` in your private shell session only (never write credentials to scripts or chat):

```powershell
$ts = Get-Date -Format "yyyyMMdd-HHmmss"
mongodump --uri="$env:MONGODB_URI" --db="eduscholar_db" --out=".\backups\eduscholar_db-$ts" --gzip
```

## 3. Safe Non-Destructive Restore Verification
**NEVER** test a backup by restoring over `eduscholar_db`. Restore into a separate temporary database (`eduscholar_restore_check`) and verify counts + unique indexes:

```powershell
mongorestore --uri="$env:MONGODB_URI" --nsFrom="eduscholar_db.*" --nsTo="eduscholar_restore_check.*" --dir=".\backups\eduscholar_db-$ts\eduscholar_db" --gzip
```

Verify document counts and indexes across all active collections:
- Core: `users`, `students`, `institutions`, `scholarships`, `eligibility_results`, `saved_scholarships`, `applications`, `audit_logs`
- Sources & Collection: `scholarship_sources`, `collection_runs`, `scholarship_review_queue`
- Notifications & Scheduler: `notifications`, `notification_preferences`, `email_deliveries`, `scheduler_locks`
- AI & Security: `ai_knowledge_documents`, `ai_recommendations`, `rate_limits`

Drop `eduscholar_restore_check` after confirming integrity.

## 4. Emergency Production Restoration Procedure
1. Place the backend in maintenance mode (stop incoming traffic).
2. Take a fresh safety `mongodump` of the current `eduscholar_db`.
3. Validate the target backup archive inside `eduscholar_restore_check` first.
4. Restore into `eduscholar_db` only with explicit owner approval:
   ```powershell
   mongorestore --uri="$env:MONGODB_URI" --db="eduscholar_db" --dir=".\backups\eduscholar_db-<timestamp>\eduscholar_db" --gzip
   ```
5. Verify `GET /api/v1/health`, collection counts, unique indexes, login, and `/scholarships/` before resuming traffic.

## 5. Local Verification Status
- On this workstation, `mongodump` and `mongorestore` are **not installed**; therefore live `mongodump`/`mongorestore` execution is **BLOCKED** until MongoDB Database Tools are installed on the backup host.
