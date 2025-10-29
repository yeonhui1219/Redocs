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
      echo "[start.sh] main.py를 찾을 수 없고 APP_MODULE도 비어있습니다."
      echo "[start.sh] 예: -e APP_MODULE=app.main:app 로 지정하세요."
      exit 1
    fi
  fi
fi

PORT="${PORT:-8000}"
echo "[start.sh] Launching: uvicorn ${MODULE} --host 0.0.0.0 --port ${PORT}"
exec uvicorn "${MODULE}" --host 0.0.0.0 --port "${PORT}"
