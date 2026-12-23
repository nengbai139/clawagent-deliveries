FROM python:3.11-slim

WORKDIR /workspace

COPY task/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY . /workspace

ENV PYTHONPATH=/workspace
ENV EMR_DATABASE_URL=postgresql+psycopg://emr:emr_local_only@postgres:5432/emr
ENV EMR_HOST=0.0.0.0
ENV EMR_PORT=8000

EXPOSE 8000

CMD ["sh", "-c", "python task/migrations/runner.py up --seed && python -m reference.solution.serve"]
