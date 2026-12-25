"""
FILE PURPOSE: P6 tests — upload and rate-limit hardening across the app.

PROMPT FOR LLM IMPLEMENTATION:
1. test_login_rate_limit: the 11th admin login attempt in a minute returns
   429 (limiter enabled via test config).
2. test_public_form_rate_limits_hold (contact and request-project).
3. test_oversized_request_returns_friendly_redirect.
4. test_disguised_upload_rejected_on_every_upload_endpoint.
5. test_private_folder_not_served_by_static_route.
6. test_cookies_httponly_and_samesite_lax; Secure flag set under the
   production config.
7. test_csrf_required_when_enabled: with WTF_CSRF_ENABLED=True a POST
   without token is rejected on one public and one admin form.

DEBUGGING:
# print("[DEBUG] running hardening tests")

OFFLINE DOCKER TEST CASES:
- All pass offline.
"""
