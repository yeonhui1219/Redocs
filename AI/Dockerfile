# AI/Dockerfile
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Seoul \
    APP_MODULE=app.main:app \
    PORT=8000 \
    HEALTH_PATH=/health

WORKDIR /app

# curl 설치 + pip 업그레이드
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --upgrade pip

# requirements 설치 (컨텍스트가 레포 루트이므로 AI/ 접두어 사용)
COPY AI/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# 실행 스크립트 복사
COPY AI/start.sh /start.sh
RUN sed -i 's/\r$//' /start.sh && chmod +x /start.sh

# 앱 코드 복사
COPY AI/app /app/app

EXPOSE 8000

# ✅ 헬스체크: curl로 /health 확인
HEALTHCHECK --interval=15s --timeout=3s --retries=10 \
  CMD curl -sf http://127.0.0.1:${PORT}${HEALTH_PATH} || exit 1

ENTRYPOINT ["/start.sh"]
