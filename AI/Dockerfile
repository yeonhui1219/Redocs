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

COPY requirements.txt .
RUN pip install -r requirements.txt

# 앱 복사
COPY app ./app

# 부트스트랩 스크립트
COPY start.sh /start.sh
RUN chmod +x /start.sh

EXPOSE ${PORT}

HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD curl -fsS http://127.0.0.1:${PORT}${HEALTH_PATH} || exit 1

ENTRYPOINT ["/start.sh"]
