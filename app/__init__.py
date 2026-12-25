"""
FILE PURPOSE: Application factory — P6 adds the site-context processor,
security headers, and final error handlers.

PROMPT FOR LLM IMPLEMENTATION:
1. Keep everything from earlier milestones.
2. Register a context processor injecting site_settings, platform_stats
   and seo_for (from app/services/site_context.py).
3. After-request hook adding headers: X-Content-Type-Options nosniff,
   X-Frame-Options SAMEORIGIN, Referrer-Policy strict-origin-when-cross-
   origin, and a Content-Security-Policy that allows self plus the CDN
   hosts used by base.html (document the allow-list in a comment; keep
   'unsafe-inline' for styles only).
4. Error handlers: 404 -> errors/404.html (404), 500 -> errors/500.html
   (500, log the exception with traceback at ERROR, rollback the DB
   session), 429 -> a short themed "Too many requests" page. Admin and
   coder areas reuse the same templates.
5. Production only: honor X-Forwarded-* via werkzeug ProxyFix when
   config TRUSTED_PROXY_COUNT > 0 (new env var, default 0).
6. Ensure PRIVATE_UPLOAD_FOLDER exists (kept from P4).

DEBUGGING:
# print("[DEBUG] P6 hooks registered: context processor, headers, error handlers")

OFFLINE DOCKER TEST CASES:
- Every response includes the nosniff and frame headers.
- GET /does-not-exist returns the themed 404 with status 404 and no stack
  trace text.
- A view that raises returns the themed 500 without exposing the
  exception message.
"""
