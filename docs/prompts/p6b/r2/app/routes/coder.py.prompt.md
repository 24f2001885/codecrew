# CHANGE an existing file - do not rewrite it from scratch

PROMPT FOR LLM IMPLEMENTATION
File: app/routes/coder.py   (owner: harshlata, phase P6B round 2)

/coder/dashboard, /coder/profile, /coder/showcase (own group only, else 404),
/coder/opportunities (granted requests only, allow-list fields).

DEBUGGING: add a module logger (or a clear flash/console message in templates).
Log each failure with context. Never log passwords, tokens or file contents.

OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
No network calls. Mail stays suppressed. Keep all existing tests passing.
