<!--
FILE PURPOSE: Deployment notes for production.

PROMPT FOR LLM IMPLEMENTATION:
1. Sections: Prerequisites; First deploy (env file, build, `flask db
   upgrade`, `python seed.py`); Moving from SQLite to PostgreSQL (dump,
   new DATABASE_URL, run migrations on an empty Postgres, test with the
   Postgres container before go-live); Backups (database dump command and
   the two upload folders: public static/uploads and private_uploads);
   Rotating secrets (SECRET_KEY, SMTP password, and REMINDER that the
   legacy server.js Gmail credentials must be rotated); Scheduled tasks
   (host cron examples — the purge commands arrive in P8); Rollback.
2. Commands only in fenced blocks; no secrets.

DEBUGGING:
<!-- Note: keep a "Troubleshooting" section with log locations. -->

OFFLINE DOCKER TEST CASES:
- Following the document top to bottom on a fresh machine reaches a
  working site (manual checklist at the end of the file).
-->
