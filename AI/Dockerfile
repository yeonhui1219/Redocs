FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Seoul \
    # 기본값: app/main.py 내 app 객체
    APP_MODULE=app.main:app \
    PORT=8000 \
    HEALTH_PATH=/health

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/* \
 && python -m pip install --upgrade pip

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# start.sh 복사 + CRLF 제거 + 실행권한
COPY start.sh /start.sh
RUN sed -i 's/\r$//' /start.sh && chmod +x /start.sh

# 앱 복사
WORKDIR /app
COPY app /app/app

ENV PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=10 CMD wget -qO- http://127.0.0.1:${PORT}/fastapi || exit 1

ENTRYPOINT ["/start.sh"]