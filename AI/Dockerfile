# AI/Dockerfile
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Seoul \
    APP_MODULE=app.main:app \
    PORT=8000 \
    # NGINX가 /fastapi/로 프록시하므로 root-path 고정
    ROOT_PATH=/fastapi \
    FORWARDED_ALLOW_IPS="*" \
    # 앱이 제공하는 헬스 엔드포인트(없으면 Jenkins에서 /docs로도 확인)
    HEALTH_PATH=/health

WORKDIR /app

# (옵션) curl 설치 및 pip 업그레이드
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --upgrade pip

# 런타임 의존성(uvicorn 포함)
# => requirements.txt 안에 fastapi/uvicorn/boto3/python-multipart/python-docx 등을 포함해두세요.
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# 실행 스크립트
COPY start.sh /start.sh
RUN sed -i 's/\r$//' /start.sh && chmod +x /start.sh

# FastAPI 소스
COPY app /app/app

EXPOSE 8000

# 컨테이너 내부 헬스체크(없으면 실패로만 기록되고 컨테이너는 계속 동작)
HEALTHCHECK --interval=15s --timeout=3s --retries=10 \
  CMD curl -sf http://127.0.0.1:${PORT}${HEALTH_PATH} || exit 1

ENTRYPOINT ["/start.sh"]
