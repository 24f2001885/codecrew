# P6B-SEED-UNIMPLEMENTED
# PROMPT FOR LLM IMPLEMENTATION
# File: tests/p6b/test_integration_r1.py   (owner: abhishek, phase P6B round 1)
# 
# Integration tests for the merged round: every v1 public and admin page still returns
# its old status; new tables exist after migration; admin_users still present;
# uploads respect MAX_FILE_BYTES; utility shell renders. These may fail on your own
# branch; they must pass at integration.
# 
# DEBUGGING: add a module logger (or a clear flash/console message in templates).
# Log each failure with context. Never log passwords, tokens or file contents.
# 
# OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
# No network calls. Mail stays suppressed. Keep all existing tests passing.
