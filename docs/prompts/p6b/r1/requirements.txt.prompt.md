# CHANGE an existing file - do not rewrite it from scratch

PROMPT FOR LLM IMPLEMENTATION
File: requirements.txt   (owner: astha, phase P6B round 1)

Add redis, rq, rq-scheduler, pyotp, cryptography at pinned versions. Remove nothing
(keep ruff, black, flake8, pre-commit, pytest, pytest-flask).

DEBUGGING: add a module logger (or a clear flash/console message in templates).
Log each failure with context. Never log passwords, tokens or file contents.

OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
No network calls. Mail stays suppressed. Keep all existing tests passing.
