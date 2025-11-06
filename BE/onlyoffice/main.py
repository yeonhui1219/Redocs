from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from jose import jwt
import uuid
from datetime import datetime, timedelta, timezone
import os
import uvicorn
from dotenv import load_dotenv

# .env 파일을 로드하여 os.environ에 주입합니다.
load_dotenv()

# --- 1. 기본 설정 및 환경 변수 로드 ---
# 실제 서버에서는 이 값들을 Docker/K8s 설정으로 주입해야 합니다.
JWT_SECRET = os.environ.get("JWT_SECRET", "my-secret-key")
MVP_PIN = os.environ.get("MVP_PIN", "123456")
BACKEND_PORT = int(os.environ.get("BACKEND_PORT", 8001))
BACKEND_PUBLIC_URL = os.environ.get("BACKEND_PUBLIC_URL", f"http://localhost:{BACKEND_PORT}")
ONLYOFFICE_SERVER_URL = os.environ.get("ONLYOFFICE_SERVER_URL", "http://localhost:8080")
ALLOWED_ORIGINS_CSV = os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000")
UPLOAD_DIRECTORY = "uploads"

app = FastAPI()

# --- 2. CORS 미들웨어 설정 ---
origins = ALLOWED_ORIGINS_CSV.split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 정적 파일 마운트 ---
os.makedirs(UPLOAD_DIRECTORY, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIRECTORY), name="uploads")

# --- 3. 인증 (MVP PIN) Dependency ---
async def verify_mvp_pin(x_mvp_pin: str = Header(None)):
    """HTTP 헤더 'X-Mvp-Pin'을 검증합니다."""
    if x_mvp_pin is None or x_mvp_pin != MVP_PIN:
        raise HTTPException(
            status_code=403,
            detail="Invalid or missing X-Mvp-Pin"
        )
    return True

# --- 4. 새로운 요청/응답 모델 정의 ---
class DraftRequest(BaseModel):
    text: str

class ViewResponse(BaseModel):
    token: str
    config: dict

# --- 5. AI 모델 호출 (Placeholder) ---
async def call_my_ai_model(text: str):
    """
    실제 AI 서버와 통신하는 로직 (e.g., requests.post)이 들어갈 자리입니다.
    현재는 더미 docx 파일 내용을 바이트로 반환합니다.
    """
    # 이 함수는 실제 AI 모델을 호출하고 docx 파일의 raw byte를 반환해야 합니다.
    # 예시:
    # response = requests.post("http://my-ai-server/generate", json={"text": text})
    # response.raise_for_status()
    # return response.content
    return b"This is a dummy document content for testing."


# --- 6. 통합 엔드포인트 (/generate-and-view) ---
@app.post("/generate-and-view", response_model=ViewResponse)
async def generate_and_view_draft(
    request: DraftRequest,
    is_pin_valid: bool = Depends(verify_mvp_pin)
):
    """AI를 통해 문서를 생성하고 OnlyOffice에서 볼 수 있는 1회용 토큰과 설정을 반환합니다."""
    
    # 1. AI 호출 및 파일 저장
    try:
        ai_response_data = await call_my_ai_model(request.text)
        
        safe_filename = f"{uuid.uuid4()}.docx"
        file_path = os.path.join(UPLOAD_DIRECTORY, safe_filename)
        
        with open(file_path, "wb") as buffer:
            buffer.write(ai_response_data)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI 문서 생성 실패: {str(e)}")

    # 2. OnlyOffice Config 생성 (공개 URL 사용)
    file_url = f"{BACKEND_PUBLIC_URL}/uploads/{safe_filename}"
    file_key = f"{safe_filename}_{datetime.now().timestamp()}"
    file_title = f"AI 초안_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
    
    config = {
        "document": {
            "fileType": "docx",
            "key": file_key,
            "title": file_title,
            "url": file_url,
        },
        "documentType": "word",
        "editorConfig": {
            "user": {"id": "guest-user", "name": "User"},
            "customization": {"forcesave": False},
        },
    }

    # 3. JWT 토큰 생성 및 반환 (5분 만료)
    payload = {
        **config,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5)
    }
    encoded_token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    
    print(f"✅ Document generated at {file_url}")
    return {"token": encoded_token, "config": config}

# --- 7. 서버 실행 ---
if __name__ == "__main__":
    # 이 부분은 로컬 테스트용입니다.
    # 실제 배포는 Dockerfile의 CMD ["uvicorn", "main:app", ...]를 통해 실행됩니다.
    print(f"Running on http://localhost:{BACKEND_PORT}...")
    uvicorn.run(app, host="0.0.0.0", port=BACKEND_PORT)
