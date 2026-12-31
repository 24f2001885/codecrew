# P6B-SEED-UNIMPLEMENTED
# PROMPT FOR LLM IMPLEMENTATION
# File: app/services/migrate_admin.py   (owner: harshlata, phase P6B round 2)
# 
# Idempotent CLI command "flask move-admin": copy the admin_users row into users with
# the same id and password_hash, role admin, email from ADMIN_SEED_EMAIL. Keep
# admin_users for rollback. Fail loudly if the email is missing.
# 
# DEBUGGING: add a module logger (or a clear flash/console message in templates).
# Log each failure with context. Never log passwords, tokens or file contents.
# 
# OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
# No network calls. Mail stays suppressed. Keep all existing tests passing.
