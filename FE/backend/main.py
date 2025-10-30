from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from jose import jwt
from datetime import datetime, timedelta, timezone

# 1. 기본 설정
app = FastAPI()
JWT_SECRET = "my-secret-key"  # Docker 컨테이너에 설정한 비밀키와 반드시 일치해야 합니다.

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
    uvicorn.run(app, host="0.0.0.0", port=8001) # 8000번 포트는 파일서버가 사용하므로 8001번 사용
