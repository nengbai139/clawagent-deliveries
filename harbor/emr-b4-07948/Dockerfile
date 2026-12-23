FROM python:3.11-slim

WORKDIR /task
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV EMR_HARBOR_ROOT=/task
