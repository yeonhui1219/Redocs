import os
from pathlib import Path
from typing import Optional, Dict

from dotenv import load_dotenv
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from openai import OpenAI, APIError, APIConnectionError, RateLimitError
from pathlib import Path


# === 환경 로드 ===
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

GMS_URL = os.getenv("GMS_URL")  # e.g., https://gms.ssafy.io/gmsapi/api.openai.com/v1
GMS_KEY = os.getenv("GMS_KEY")
REPORT_MODEL = os.getenv("REPORT_MODEL", "gpt-4o-mini")

PROMPT_PATH = BASE_DIR / "prompts" / "report.prompt.md"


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
        # 간단한 키:값만 붙여줌 (길어지면 요약해서 넣거나 tool-calls로 분리)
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


# ===== CLI 사용 예시 =====
if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Draft → Report generator (GMS + gpt-4o-mini)")
    ap.add_argument("--in", dest="infile", type=str, help="입력 텍스트 파일 경로", required=False)
    ap.add_argument("--text", dest="text", type=str, help="직접 입력 텍스트(파일 대신)", required=False)
    ap.add_argument("--title", dest="title", type=str, help="메타: 문서 제목(선택)", required=False)
    ap.add_argument("--author", dest="author", type=str, help="메타: 작성자(선택)", required=False)
    args = ap.parse_args()

    if not args.text and not args.infile:
        raise SystemExit("입력 필요: --text 또는 --in <파일경로>")

    if args.infile:
        content = Path(args.infile).read_text(encoding="utf-8")
    else:
        content = args.text

    meta = {}
    if args.title:  meta["title"]  = args.title
    if args.author: meta["author"] = args.author

    report = generate_report(content, meta)
    print(report)

    saved = save_report(report, BASE_DIR, "outputs/input.txt")
    print(f"\n[Saved] {saved}")