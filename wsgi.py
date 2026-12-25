"""
FILE PURPOSE: Production entrypoint — P6 finalizes it for Gunicorn.

PROMPT FOR LLM IMPLEMENTATION:
1. Keep load_dotenv() before importing the factory and the `app` object.
2. Default FLASK_ENV to "production" when unset in this file only (dev
   uses `flask run`).
3. Do not call app.run() unless __main__.

DEBUGGING:
# print("[DEBUG] wsgi.py loaded for Gunicorn")

OFFLINE DOCKER TEST CASES:
- `gunicorn -w 1 -b 127.0.0.1:8000 wsgi:app` starts and GET /health-less
  home returns 200 in an integration smoke test.
"""
