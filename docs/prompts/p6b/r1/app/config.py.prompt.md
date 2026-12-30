# CHANGE an existing file - do not rewrite it from scratch

PROMPT FOR LLM IMPLEMENTATION
File: app/config.py   (owner: astha, phase P6B round 1)

Add REDIS_URL, MAX_FILE_BYTES (5 MB), PRIVATE_UPLOAD_FOLDER (keep if present),
CLAMAV_HOST, TOTP_ENCRYPTION_KEY, BASE_URL. Raise MAX_CONTENT_LENGTH to 25 MB
ONLY after uploads use MAX_FILE_BYTES for the per-file check.

DEBUGGING: add a module logger (or a clear flash/console message in templates).
Log each failure with context. Never log passwords, tokens or file contents.

OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
No network calls. Mail stays suppressed. Keep all existing tests passing.
