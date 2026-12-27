FROM python:3.11-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-pipeline.txt /app/requirements-pipeline.txt
RUN pip install --no-cache-dir -r /app/requirements-pipeline.txt

COPY . /app

ENV PIPELINE_BACKEND=auto \
    PIPELINE_DSN=postgresql://pipeline:pipeline@postgres:5432/pipeline_test \
    PIPELINE_SEED_PATH=fixtures/usage_events.json

CMD ["bash"]
