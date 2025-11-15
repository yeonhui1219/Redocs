# AI/report_api.py

import os
from pathlib import Path
from typing import Optional, Dict

from dotenv import load_dotenv
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from openai import OpenAI, APIError, APIConnectionError, RateLimitError

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

# === 환경 로드 ===
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

GMS_URL = os.getenv("GMS_URL")  # e.g., https://gms.ssafy.io/gmsapi/api.openai.com/v1
GMS_KEY = os.getenv("GMS_KEY")
REPORT_MODEL = os.getenv("REPORT_MODEL", "gpt-4o-mini")

PROMPT_PATH = (BASE_DIR / ".." / "prompts" / "draft.md").resolve()

router = APIRouter()  # FastAPI 라우터


# ===== 내부 유틸 =====
def load_prompt(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8")


def build_messages(system_prompt: str, user_text: str, meta: Optional[Dict] = None):
    """
    system: 프롬프트 튜닝 파일 전체
    user:   실제 입력 초안을 명시적으로 구분자와 함께 전달
    """
    # 템플릿 치환
    filled = system_prompt.replace("{{USER_DRAFT}}", user_text.strip())

    # 필요 시 메타 정보도 user 메시지에 추가 (선택)
    meta_note = ""
    if meta:
        pairs = "; ".join(f"{k}={v}" for k, v in meta.items())
        meta_note = f"\n\n[메타정보] {pairs}"

    return [
        {"role": "system", "content": filled},
        {"role": "user", "content": "위 지시문에 따라 보고서를 완성해 주세요." + meta_note},
    ]


def get_client() -> OpenAI:
    if not GMS_URL or not GMS_KEY:
        raise RuntimeError("GMS_URL 또는 GMS_KEY가 .env에 없습니다.")
    # OpenAI 호환 GMS 프록시로 라우팅
    return OpenAI(base_url=GMS_URL, api_key=GMS_KEY)


@retry(
    reraise=True,
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=0.8, min=1, max=8),
    retry=retry_if_exception_type((APIError, APIConnectionError, RateLimitError)),
)
def call_model(messages, model: str = REPORT_MODEL, temperature: float = 0.3, max_tokens: int = 1200) -> str:
    client = get_client()
    resp = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return (resp.choices[0].message.content or "").strip()


def generate_report(user_text: str, meta: Optional[Dict] = None) -> str:
    """
    입력 텍스트(user_text)를 보고서 형식으로 변환한 결과를 문자열로 반환.
    """
    system_prompt = load_prompt(PROMPT_PATH)
    msgs = build_messages(system_prompt, user_text, meta)
    return call_model(msgs)


def save_report(text: str, base_dir: Path, rel_path: str = "outputs/input.txt") -> Path:
    out_path = base_dir / rel_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    return out_path


# ===== FastAPI용 스키마 =====
class ReportRequest(BaseModel):
    text: str
    meta: Optional[Dict[str, str]] = None
    save: bool = True  # True면 /outputs/input.txt 에 저장


class ReportResponse(BaseModel):
    report: str
    saved_path: Optional[str] = None


# ===== 엔드포인트 =====
@router.post("/report", response_model=ReportResponse)
async def create_report(payload: ReportRequest):
    """
    텍스트 초안을 받아서 보고서를 생성하고, 옵션에 따라 파일로 저장.
    """
    try:
        report = generate_report(payload.text, payload.meta)
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except RuntimeError as e:
        # GMS_URL / GMS_KEY 누락 등
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"모델 호출 에러: {e}")

    saved_path: Optional[str] = None
    if payload.save:
        saved = save_report(report, BASE_DIR, "outputs/input.txt")
        saved_path = str(saved)

    return ReportResponse(report=report, saved_path=saved_path)


# 테스트용 간단 health 체크
@router.get("/report/health")
async def report_health():
    return {"status": "ok"}
