# P6B-SEED-UNIMPLEMENTED
# PROMPT FOR LLM IMPLEMENTATION
# File: app/services/files.py   (owner: astha, phase P6B round 2)
# 
# store(), can_download(), and idempotent "flask backfill-files" for old attachments,
# verifying checksums. Infected or pending files are not downloadable.
# 
# DEBUGGING: add a module logger (or a clear flash/console message in templates).
# Log each failure with context. Never log passwords, tokens or file contents.
# 
# OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
# No network calls. Mail stays suppressed. Keep all existing tests passing.
