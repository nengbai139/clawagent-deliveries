FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# The workspace is the initial (baseline) environment. When APP_TARGET is
# reference_solution the reference overlay is copied over it at build time.
ARG APP_TARGET=workspace
COPY workspace/ /app/
COPY reference_solution/ /tmp/reference_solution/
RUN if [ "$APP_TARGET" = "reference_solution" ]; then cp -r /tmp/reference_solution/. /app/; fi \
    && rm -rf /tmp/reference_solution

EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers ${APP_WORKERS:-3}"]
