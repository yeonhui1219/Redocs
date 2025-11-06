FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Seoul \
    APP_MODULE=app.main:app \
    PORT=8000 \
    HEALTH_PATH=/health

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/* \
 && python -m pip install --upgrade pip

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY start.sh /start.sh
RUN sed -i 's/\r$//' /start.sh && chmod +x /start.sh

COPY app /app/app

EXPOSE 8000

# ✅ curl 사용 + 올바른 경로 사용
HEALTHCHECK --interval=15s --timeout=3s --retries=10 \
  CMD curl -sf http://127.0.0.1:${PORT}${HEALTH_PATH} || exit 1

ENTRYPOINT ["/start.sh"]
