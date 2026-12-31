# CHANGE an existing file - do not rewrite it from scratch

PROMPT FOR LLM IMPLEMENTATION
File: app/__init__.py   (owner: harshlata, phase P6B round 2)

User loader on users with get_id "user:<id>:<session_version>"; reject non-active
users. Register accounts, buyer, coder, student and files blueprints, and the
move-admin command.

DEBUGGING: add a module logger (or a clear flash/console message in templates).
Log each failure with context. Never log passwords, tokens or file contents.

OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
No network calls. Mail stays suppressed. Keep all existing tests passing.
