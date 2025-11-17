FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 TZ=Asia/Seoul APP_MODULE=app.main:app PORT=8000 \
    ROOT_PATH=/fastapi HEALTH_PATH=/health FORWARDED_ALLOW_IPS="*"

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --upgrade pip

# ⬇️ 컨텍스트가 AI/ 이므로 'AI/' 접두사 제거
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY start.sh /start.sh
RUN sed -i 's/\r$//' /start.sh && chmod +x /start.sh

# FastAPI 소스
COPY app /app/app

# ai-doc-checker 리소스
COPY create-temp/ai-doc-checker /app/ai-doc-checker

# 규칙 생성 소스
COPY rule /app/rule

# 쓰기 경로 보장
RUN mkdir -p /app/ai-doc-checker/data /app/ai-doc-checker/output \
 && chmod -R 775 /app/ai-doc-checker

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --retries=10 \
  CMD curl -sf http://127.0.0.1:${PORT}${HEALTH_PATH} || exit 1

ENTRYPOINT ["/start.sh"]
