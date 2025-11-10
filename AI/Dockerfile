# AI/Dockerfile
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 TZ=Asia/Seoul APP_MODULE=app.main:app PORT=8000 ROOT_PATH=/fastapi HEALTH_PATH=/health
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/* && python -m pip install --upgrade pip

COPY AI/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY AI/start.sh /start.sh
RUN sed -i 's/\r$//' /start.sh && chmod +x /start.sh

# ✅ 소스 복사
COPY AI/app /app/app
# ✅ ai-doc-checker 복사 (네 폴더 구조 기준)
COPY AI/create-temp/ai-doc-checker /app/ai-doc-checker

# ✅ 쓰기 경로 보장
RUN mkdir -p /app/ai-doc-checker/data /app/ai-doc-checker/output && chmod -R 775 /app/ai-doc-checker

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=10 CMD curl -sf http://127.0.0.1:${PORT}${HEALTH_PATH} || exit 1
ENTRYPOINT ["/start.sh"]
