# BE/onlyoffice/8081/main.py - 테스트용 FastAPI 서버

import os
import uuid
import shutil
from datetime import datetime, timedelta, timezone

import uvicorn
from fastapi import FastAPI, File, UploadFile, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from jose import jwt
from dotenv import load_dotenv

import re
from urllib.parse import quote

# --- 1. 기본 설정 및 환경 변수 로드 ---
load_dotenv()

# .env 파일 또는 환경 변수에서 설정값을 가져옵니다.
JWT_SECRET = os.getenv("JWT_SECRET", "my-secret-key")
SERVER_PORT = 8081
# 다른 개발자도 사용 가능하도록 .env에서 URL을 읽어옵니다.
BACKEND_PUBLIC_URL = os.getenv("BACKEND_PUBLIC_URL", f"http://host.docker.internal:{SERVER_PORT}")

UPLOAD_DIRECTORY = "uploads"

app = FastAPI()

# --- 2. CORS 및 정적 파일 설정 ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 테스트 목적이므로 모든 출처 허용
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(UPLOAD_DIRECTORY, exist_ok=True)
app.mount(f"/{UPLOAD_DIRECTORY}", StaticFiles(directory=UPLOAD_DIRECTORY), name="uploads")

# --- 3. API 구현 ---

@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    """파일을 업로드하고 접근 가능한 URL을 반환합니다."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is missing.")

    # 파일명에서 공백과 특수문자를 안전한 문자로 변경합니다.
    # 예: "sample (4).docx" -> "sample_4_.docx"
    sanitized_original_filename = re.sub(r'[\\/:*?\"<>|()\s]', '_', file.filename)

    # 고유한 파일 이름 생성
    safe_filename = f"{uuid.uuid4()}_{sanitized_original_filename}"
    file_path = os.path.join(UPLOAD_DIRECTORY, safe_filename)

    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    finally:
        file.file.close()

    # 파일명을 URL 인코딩하여 최종 URL 생성
    file_url = f"{BACKEND_PUBLIC_URL}/{UPLOAD_DIRECTORY}/{quote(safe_filename)}"
    print(f"✅ File uploaded: {file.filename} -> {file_url}")
    return {"fileUrl": file_url, "originalFilename": file.filename}


@app.post("/api/generate-token")
async def generate_token(config: dict = Body(...)):
    """OnlyOffice용 JWT 토큰을 생성합니다."""
    payload = {
        **config,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30) # 토큰 유효시간 30분
    }
    encoded_token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    print(f"✅ JWT Token generated for: {config.get('document', {}).get('title')}")
    return {"token": encoded_token}


@app.post("/api/onlyoffice/callback")
async def onlyoffice_callback(data: dict = Body(...)):
    """OnlyOffice 저장 콜백을 처리합니다."""
    print("✅ Received callback from OnlyOffice:", data)
    
    # status가 2 또는 3일 때 (저장 완료), 백엔드는 data.url에서 최신 파일을 다운로드하여
    # 원본 파일을 덮어쓰는 로직을 실제로는 구현해야 합니다.
    if data.get("status") in [2, 3]:
        print("✅ Document saved successfully. Download from:", data.get("url"))

    return {"error": 0} # OnlyOffice에 성공 응답


@app.get("/")
def read_root():
    return {"message": "OnlyOffice Test Backend is running on port 8081."}


# --- 4. 서버 실행 ---
if __name__ == "__main__":
    print(f"🚀 Starting OnlyOffice Test Server on http://localhost:{SERVER_PORT}")
    uvicorn.run(app, host="0.0.0.0", port=SERVER_PORT)
