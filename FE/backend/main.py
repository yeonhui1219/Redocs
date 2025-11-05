from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from jose import jwt
import re
import uuid
from datetime import datetime, timedelta, timezone
import shutil
import os

# 1. 기본 설정
app = FastAPI()
JWT_SECRET = "my-secret-key"  # Docker 컨테이너에 설정한 비밀키와 반드시 일치해야 합니다.

# --- Upload Endpoint ---
UPLOAD_DIRECTORY = os.path.join(os.path.dirname(__file__), "uploads")
# 업로드 폴더를 정적 파일 경로로 마운트합니다.
# 이제 /uploads/{filename} 으로 파일에 접근할 수 있습니다.
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIRECTORY), name="uploads")


# 2. CORS 미들웨어 설정
# FE (localhost:3000)에서의 요청을 허용합니다.
origins = [
    "http://localhost:3000",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 3. 요청/응답 모델 정의
class DocumentConfig(BaseModel):
    document: dict
    documentType: str
    editorConfig: dict

class TokenResponse(BaseModel):
    token: str


class UploadResponse(BaseModel):
    fileUrl: str
    key: str
    title: str

@app.post("/upload", response_model=UploadResponse)
async def upload_file(file: UploadFile = File(...)):
    """파일을 업로드받아 UUID로 저장하고, 원본 파일명은 제목으로 사용합니다."""
    # --- 파일 형식 검증 로직 ---
    allowed_types = ['docx', 'pdf', 'hwp', 'hwpx']
    original_filename = file.filename
    file_extension = original_filename.split('.')[-1].lower() if '.' in original_filename else ''
    if file_extension not in allowed_types:
        raise HTTPException(
            status_code=400, 
            detail=f"Unsupported file type: .{file_extension}. Allowed types are: {', '.join(allowed_types)}"
        )
    # --------------------------------

    # --- UUID 기반의 안전한 파일명 생성 ---
    safe_filename = f"{uuid.uuid4()}.{file_extension}"
    # -------------------------------------

    # 업로드 폴더가 없으면 생성
    os.makedirs(UPLOAD_DIRECTORY, exist_ok=True)
    
    file_path = os.path.join(UPLOAD_DIRECTORY, safe_filename)
    
    # 파일 저장
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    print(f"✅ File '{original_filename}' uploaded and saved as '{safe_filename}'")
    
    # OnlyOffice 컨테이너가 접근할 URL을 `host.docker.internal:8001`로 변경합니다.
    # 이는 컨테이너가 호스트 머신(이 코드를 실행하는 PC)에 접근할 수 있도록 보장합니다.
    file_url = f"http://host.docker.internal:8001/uploads/{safe_filename}"
    
    # OnlyOffice가 사용할 고유 키 (안전한 파일명 사용)
    file_key = f"{safe_filename}_{datetime.now().timestamp()}"
    
    return {
        "fileUrl": file_url,
        "key": file_key,
        "title": original_filename, # 제목은 원본 한글 파일명 사용
    }
# -----------------------

# --- Text Form Properties Endpoint ---
class SentenceRequest(BaseModel):
    sentence: str

class TextFormProperties(BaseModel):
    key: str
    tip: str
    required: bool
    placeholder: str
    maxCharacters: int
    comb: bool
    multiLine: bool
    autoFit: bool

class TextFormResponse(BaseModel):
    form_properties: TextFormProperties

@app.post("/api/correct-sentence", response_model=TextFormResponse)
async def correct_sentence(request: SentenceRequest):
    """요청받은 문장을 교정하는 대신, '오늘의 저녁 메뉴' 텍스트 폼 속성을 반환합니다."""
    print(f"Received sentence (for context): {request.sentence}")
    
    form_data = TextFormProperties(
        key="DinnerMenu",
        tip="오늘의 저녁 메뉴를 입력하세요",
        required=True,
        placeholder="오늘의 저녁 메뉴",
        maxCharacters=50,
        comb=False,
        multiLine=False,
        autoFit=True
    )
    
    print(f"Returning text form properties for '오늘의 저녁 메뉴'.")
    return {"form_properties": form_data}
# --------------------------------


# 4. JWT 토큰 생성 API 엔드포인트
@app.post("/generate-token", response_model=TokenResponse)
def generate_token(config: DocumentConfig):
    """Frontend로부터 OnlyOffice config를 받아 JWT 토큰을 생성하여 반환합니다."""
    # Pydantic 모델을 Python dict로 변환
    # payload = config.dict() # 전체 객체 대신, 명시적으로 필드 지정
    payload = {
        "document": config.document,
        "editorConfig": config.editorConfig,
    }

    # 보안을 위해 토큰 만료 시간 (5분) 추가
    payload["exp"] = datetime.now(timezone.utc) + timedelta(minutes=5)
    
    # JWT 토큰 생성
    encoded_token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    
    print(f"✅ Token generated successfully.")
    return {"token": encoded_token}

# 5. 서버 실행 (개발용)
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)