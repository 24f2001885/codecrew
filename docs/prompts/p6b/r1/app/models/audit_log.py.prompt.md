# CHANGE an existing file - do not rewrite it from scratch

PROMPT FOR LLM IMPLEMENTATION
File: app/models/audit_log.py   (owner: harshlata, phase P6B round 1)

Append-only audit_logs: actor_id string (no FK), action, target_type, target_id,
summary, details JSON, ip_address, created_at.

DEBUGGING: add a module logger (or a clear flash/console message in templates).
Log each failure with context. Never log passwords, tokens or file contents.

OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
No network calls. Mail stays suppressed. Keep all existing tests passing.
