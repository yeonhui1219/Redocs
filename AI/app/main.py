from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import endpoints

app = FastAPI()

origins = [
    "https://k13e109.p.ssafy.io",
    "localhost"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,        # 허용할 출처 리스트
    allow_credentials=True,
    allow_methods=["*"],          # 모든 HTTP 메서드 허용
    allow_headers=["*"],          # 모든 헤더 허용
)

app.include_router(endpoints.router)
