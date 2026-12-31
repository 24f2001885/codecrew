# CHANGE an existing file - do not rewrite it from scratch

PROMPT FOR LLM IMPLEMENTATION
File: app/security/decorators.py   (owner: harshlata, phase P6B round 2)

Add roles_required(*roles). Keep super_admin_required as an alias so existing admin
routes work. Remove the CoderUser branch.

DEBUGGING: add a module logger (or a clear flash/console message in templates).
Log each failure with context. Never log passwords, tokens or file contents.

OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
No network calls. Mail stays suppressed. Keep all existing tests passing.
