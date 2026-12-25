FROM python:3.12-slim
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN pip install --no-cache-dir playwright==1.66.1 \
    && playwright install --with-deps chromium
WORKDIR /verifier
COPY verify.py ui_checks.py /verifier/
CMD ["python3", "/verifier/verify.py"]
