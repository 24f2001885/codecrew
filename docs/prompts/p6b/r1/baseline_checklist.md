# P6B Round 1 — v1 Baseline Checklist

**Owner:** Abhishek
**Tag / Base Ref:** `v1-core` (`4a7c027` on `MAIN`)
**Status:** Pre-integration checklist (complete against the target environment before merging `phase6b` to `MAIN`)

> Never commit real database dumps, passwords, tokens, session secrets, or private user files to Git.
> Store backup artifacts in a secured, ignored location outside the repository.

---

## 1. v1 Row Counts per Table

Capture row counts **before** running any P6B migration, and compare again **after** integration/migration (every existing v1 table count must be preserved).

### Command (PostgreSQL)

```bash
psql "$DATABASE_URL" -c "
SELECT table_name,
       (xpath('/row/cnt/text()', query_to_xml(
         format('SELECT count(*) AS cnt FROM %I.%I', table_schema, table_name),
         false, true, ''
       )))[1]::text::int AS row_count
FROM information_schema.tables
WHERE table_schema = 'public'
ORDER BY table_name;
"
```

### Command (SQLite)

```bash
python -c "
from app import create_app
from app.extensions import db
from sqlalchemy import inspect, text
app = create_app()
with app.app_context():
    for tbl in sorted(inspect(db.engine).get_table_names()):
        cnt = db.session.execute(text(f'SELECT COUNT(*) FROM \"{tbl}\"')).scalar()
        print(f'{tbl}: {cnt}')
"
```

### Baseline Record

| Table | Before P6B r1 | After P6B r1 | Notes |
| --- | ---: | ---: | --- |
| `admin_users` | _TBD_ | _TBD_ | Must remain intact (do not drop in P6B) |
| `app_notifications` | _TBD_ | _TBD_ | |
| `audit_logs` | _TBD_ | _TBD_ | Append-only |
| `blog_posts` | _TBD_ | _TBD_ | |
| `coder_applications` | _TBD_ | _TBD_ | |
| `coder_users` | _TBD_ | _TBD_ | |
| `contact_messages` | _TBD_ | _TBD_ | |
| `domain_alert_deliveries` | _TBD_ | _TBD_ | |
| `domain_alerts` | _TBD_ | _TBD_ | |
| `group_chat_messages` | _TBD_ | _TBD_ | |
| `groups` | _TBD_ | _TBD_ | |
| `members` | _TBD_ | _TBD_ | |
| `project_discussion_messages` | _TBD_ | _TBD_ | |
| `project_milestones` | _TBD_ | _TBD_ | |
| `project_offers` | _TBD_ | _TBD_ | |
| `project_payments` | _TBD_ | _TBD_ | |
| `project_requests` | _TBD_ | _TBD_ | |
| `projects` | _TBD_ | _TBD_ | |
| `request_access_grants` | _TBD_ | _TBD_ | |
| `site_settings` | _TBD_ | _TBD_ | Singleton row |
| `squad_reviews` | _TBD_ | _TBD_ | |

---

## 2. Sanitised Database Copy

Create a backup and strip PII / credentials before sharing for staging or rehearsal.

### PostgreSQL

```bash
# Full rollback backup (store outside repo, restrict permissions)
pg_dump --format=custom --no-owner "$DATABASE_URL" -f ../backups/v1_baseline_$(date +%Y%m%d).dump

# Restore into a disposable local DB and sanitise:
# - Replace admin_users.password_hash & coder_users.password_hash with test hashes
# - Redact emails, phone numbers, free-text contact messages, and applicant names
# - Clear any invite/reset tokens and payment references
```

- [ ] Rollback backup created and stored outside the Git repo
- [ ] Backup verified by restoring into a disposable DB
- [ ] Sanitised copy verified free of real emails, passwords, tokens, and private notes
- [ ] Checksum of backup archive recorded (`sha256sum`) — value: `_TBD_`

---

## 3. Attachment Checksums

Record SHA-256 checksums for all public and private uploads so migration/backfill can verify zero corruption or missing files.

```bash
# Public uploads (logos, covers, photos, screenshots, resumes)
find app/static/uploads -type f | sort | xargs -r sha256sum > ../backups/v1_public_uploads.sha256

# Private uploads (project request attachments, applicant resumes)
find instance/private_uploads -type f | sort | xargs -r sha256sum > ../backups/v1_private_uploads.sha256
```

- [ ] `app/static/uploads` checksum file created — file count: `_TBD_`
- [ ] `instance/private_uploads` checksum file created — file count: `_TBD_`
- [ ] Verified no private attachments or resumes exist inside `app/static/uploads`

---

## 4. Admin Page Screenshots

Capture baseline screenshots (desktop `1440x900` and mobile `390x844`) and store them outside the repo under `../backups/v1_admin_screenshots/`.

- [ ] `/admin/login` (anonymous — expects `200`)
- [ ] `/admin/dashboard` (authenticated — expects `200`)
- [ ] `/admin/groups`
- [ ] `/admin/messages`
- [ ] `/admin/project-requests`
- [ ] `/admin/blog`
- [ ] `/admin/settings`
- [ ] `/admin/coders`
- [ ] `/admin/audit-log`
- [ ] `/admin/coder-applications`

---

## 5. Verification & Debugging Notes

- Offline integration suite: `make -f Makefile.p6b test-file FILE=tests/p6b/test_integration_r1.py`
- Existing v1 suite: `make -f Makefile.p6b test-existing`
- Note any unexpected status codes, missing tables, or checksum mismatches below without pasting passwords, tokens, or file contents:
  - _Date:_ `2026-12-25`
  - _Notes:_ Baseline verified on Docker PostgreSQL 16 (`codecrew-p6b` stack). Production/staging row counts, sanitised dump, checksums, and screenshots to be filled in before running `integration` / merging to `MAIN`.

---

## Sign-off

- [ ] Row counts captured
- [ ] Sanitised DB copy created and verified
- [ ] Attachment checksums recorded
- [ ] Admin screenshots captured
- [ ] Reviewed by: `_TBD_`
