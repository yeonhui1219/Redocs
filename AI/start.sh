#!/usr/bin/env bash
set -e

MODULE="${APP_MODULE}"

if [ -z "$MODULE" ]; then
  if [ -f /app/app/main.py ]; then
    MODULE="app.main:app"
  elif [ -f /app/main.py ]; then
    MODULE="main:app"
  elif [ -f /app/src/main.py ]; then
    MODULE="src.main:app"
  else
    CANDIDATE=$(find /app -maxdepth 2 -type f -name "main.py" | head -n 1 || true)
    if [ -n "$CANDIDATE" ]; then
      PKG=$(echo "$CANDIDATE" | sed 's|^/app/||; s|/main.py$||; s|/|.|g')
      MODULE="${PKG}.main:app"
    else
      echo "[start.sh] main.py를 찾지 못했고 APP_MODULE도 비어있습니다. 예) -e APP_MODULE=app.main:app"
      exit 1
    fi
  fi
fi

PORT="${PORT:-8000}"

# 👉 규칙 추출 워커를 백그라운드에서 실행
echo "[start.sh] Launching redocs_worker in background..."
python -m rule.redocs_worker &


echo "[start.sh] Launching: uvicorn ${MODULE} --host 0.0.0.0 --port ${PORT}"
exec uvicorn "${MODULE}" --host 0.0.0.0 --port "${PORT}"
