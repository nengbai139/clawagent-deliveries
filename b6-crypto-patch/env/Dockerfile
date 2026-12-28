# Build from the b6-crypto-patch directory:
#   docker build -f env/Dockerfile -t b6-crypto-patch .
#   docker run --rm b6-crypto-patch
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /task

COPY env/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY task.md SOURCES.md /task/
COPY env/ /task/env/
COPY scripts/ /task/scripts/
COPY rubric/ /task/rubric/
COPY model_runs/ /task/model_runs/

CMD ["sh", "-c", "python scripts/poc.py && python scripts/verify_patch.py && python scripts/grade_model_output.py"]
