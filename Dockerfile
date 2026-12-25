# FILE PURPOSE: Production-ready image — P6 finalization.
#
# PROMPT FOR LLM IMPLEMENTATION:
# 1. Keep the P0 base (python:3.12-slim, env vars, requirements first).
# 2. Create a non-root user "app" and run the container as that user;
#    chown the instance/ folder so private uploads are writable.
# 3. HEALTHCHECK using python -c to request http://127.0.0.1:5000/ and exit
#    non-zero on failure.
# 4. CMD stays: gunicorn -w 4 -b 0.0.0.0:5000 wsgi:app
#
# DEBUGGING:
# # RUN echo "[DEBUG] switching to non-root user"
#
# OFFLINE DOCKER TEST CASES:
# - The built image runs as a non-root user (`id -u` is not 0).
# - HEALTHCHECK reports healthy once the app is up.
