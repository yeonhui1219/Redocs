# BE/onlyoffice/8081/main.py - 로컬 업로드 및 OnlyOffice 연동 서버

import os
import uuid
import shutil
from datetime import datetime, timedelta, timezone

import uvicorn
from fastapi import FastAPI, HTTPException, Body, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from jose import jwt
from dotenv import load_dotenv
from pydantic import BaseModel

# --- 1. 설정 및 환경 변수 로드 ---
load_dotenv()

JWT_SECRET = os.getenv("JWT_SECRET", "my-secret-key")
SERVER_PORT = 8081
UPLOAD_DIR = "uploads"

# 업로드 디렉토리 생성
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = FastAPI()

# --- 2. CORS 및 정적 파일 설정 ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# 'uploads' 디렉토리를 '/uploads' 경로로 정적 파일 제공
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# --- 3. 요청/응답 모델 정의 ---
class UploadResponse(BaseModel):
    fileUrl: str
    key: str
    title: str

# --- 4. API 구현 ---

@app.post("/api/upload", response_model=UploadResponse)
async def upload_file(file: UploadFile = File(...)):
    """파일을 업로드받아 UUID로 저장하고, OnlyOffice 접근용 URL을 반환합니다."""
    # 파일 형식 검증 (docx만 허용)
    original_filename = file.filename
    if not original_filename.lower().endswith('.docx'):
        raise HTTPException(
            status_code=400, 
            detail="Unsupported file type. Only .docx files are allowed."
        )

    # UUID 기반의 안전한 파일명 생성
    file_extension = ".docx"
    safe_filename = f"{uuid.uuid4()}{file_extension}"
    file_path = os.path.join(UPLOAD_DIR, safe_filename)
    
    # 파일 저장
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        print(f"✅ File ''{original_filename}'' uploaded and saved as ''{safe_filename}''")
    except Exception as e:
        print(f"❌ Error saving file: {e}")
        raise HTTPException(status_code=500, detail="Could not save file.")
    
    # OnlyOffice 컨테이너가 호스트 머신에 접근할 URL 생성
    # Docker 실행 환경을 고려하여 host.docker.internal 사용
    file_url = f"http://host.docker.internal:{SERVER_PORT}/uploads/{safe_filename}"
    
    # OnlyOffice가 문서를 고유하게 식별하는 키 (변경 시 강제 저장 유도 가능)
    file_key = f"{safe_filename}_{datetime.now().timestamp()}"
    
    return {
        "fileUrl": file_url,
        "key": file_key,
        "title": original_filename, # 제목은 원본 파일명 사용
    }


@app.post("/api/generate-token")
async def generate_token(config: dict = Body(...)):
    """OnlyOffice용 JWT 토큰을 생성합니다."""
    payload = {
        **config,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30)
    }
    encoded_token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    return {"token": encoded_token}


@app.post("/api/onlyoffice/callback")
async def onlyoffice_callback(data: dict = Body(...)):
    """OnlyOffice 저장 콜백을 처리합니다."""
    print("✅ Received callback from OnlyOffice:", data)
    if data.get("status") == 2:
        # status 2: 문서가 편집되고 저장 준비가 되었음을 의미
        # 로컬 저장 환경에서는 OnlyOffice가 직접 파일을 덮어쓰므로,
        # 이 콜백에서는 파일 변경 이력을 남기거나 백업하는 등의 추가 로직을 구현할 수 있습니다.
        print("✅ Document saved successfully by OnlyOffice.")
    return {"error": 0} # OnlyOffice에 성공적으로 처리되었음을 알림


# --- 5. 서버 실행 ---
if __name__ == "__main__":
    print(f"🚀 Starting Local Upload Server for OnlyOffice on http://localhost:{SERVER_PORT}")
    uvicorn.run(app, host="0.0.0.0", port=SERVER_PORT)