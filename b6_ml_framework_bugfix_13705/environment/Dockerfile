FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /workspace

# 构建上下文 = environment/ 目录：docker build -t tensorgraph-13705 environment/
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY src/ /workspace/environment/src/
COPY init.sh /workspace/environment/init.sh
RUN chmod +x /workspace/environment/init.sh \
    && PYTHONPATH=/workspace/environment python3 -c "import src; print('TensorGraph import OK')"

CMD ["bash", "/workspace/environment/init.sh"]
