# app/core/config.py
import os, sys
from pathlib import Path
from dotenv import load_dotenv
import boto3
from botocore.config import Config

API_PREFIX = "/fastapi"

# env 로드
ROOT = Path(__file__).resolve().parents[3]  # core 폴더 추가로 한 단계 더 올라감
load_dotenv(ROOT / ".env")
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=True)  # core 폴더 추가로 한 단계 더 올라감

AWS_REGION = os.getenv("AWS_REGION", "ap-northeast-2")
S3_BUCKET  = os.getenv("S3_BUCKET", "e109-redocs")
FINAL_PREFIX    = os.getenv("S3_PREFIX_FINAL", "final")
RENDERED_PREFIX = os.getenv("S3_PREFIX_RENDERED", "rendered")
FINAL_BASE_KEY_DEFAULT = os.getenv("FINAL_BASE_RULE_KEY", "final/base_public_v5.json")

LOCAL_MODE = os.getenv("LOCAL_MODE", "false").lower() == "true"
JOBS_READY_BASE = os.getenv("JOBS_READY_BASE", "https://redocs.co.kr/api/jobs")

def detect_aidc_home() -> Path:
    env = os.getenv("AIDC_HOME")
    if env and Path(env).exists():
        return Path(env).resolve()
    here = Path(__file__).resolve().parents[2]  # core 폴더 추가로 한 단계 더 올라감
    for c in [
        here / "create-temp" / "ai-doc-checker",
        here / "ai-doc-checker",
        here.parent / "AI" / "create-temp" / "ai-doc-checker",
        here.parent / "AI" / "ai-doc-checker",
    ]:
        if c.exists():
            return c.resolve()
    raise RuntimeError("ai-doc-checker 위치를 찾지 못했습니다. AIDC_HOME을 지정하세요.")

AIDC_HOME  = detect_aidc_home()
RULE_DIR   = AIDC_HOME / "data" / "rules"
OUTPUT_DIR = AIDC_HOME / "output"

WS_ROOT    = Path(os.getenv("WS_ROOT", str(AIDC_HOME)))
WS_RULE_DIR = WS_ROOT / "data" / "rules"
WS_INDEX    = WS_ROOT / "index"

CFG = Config(retries={"max_attempts": 5, "mode": "standard"})
s3  = boto3.client("s3", region_name=AWS_REGION, config=CFG)
PY  = sys.executable

# ai-doc-checker 모듈 import (모듈 레벨에서 한 번만)
sys.path.insert(0, str(AIDC_HOME))
from checker.text_preprocessor import preprocess_markdown_input

