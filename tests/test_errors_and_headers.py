"""
FILE PURPOSE: P6 tests — error pages and security headers.

PROMPT FOR LLM IMPLEMENTATION:
1. test_404_is_themed_and_has_no_traceback.
2. test_500_is_themed_and_hides_exception_text (register a test route that
   raises).
3. test_429_page_for_rate_limited_request.
4. test_security_headers_present_on_every_response.
5. test_group_page_has_unique_seo_tags_and_valid_jsonld.

DEBUGGING:
# print("[DEBUG] running error/header tests")

OFFLINE DOCKER TEST CASES:
- All pass offline.
"""
