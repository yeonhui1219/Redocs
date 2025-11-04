"""전역 설정"""
import os
from pathlib import Path

# .env 파일 로드 (python-dotenv 사용)
try:
    from dotenv import load_dotenv
    # 프로젝트 루트 디렉토리의 .env 파일 로드
    env_path = Path(__file__).parent / '.env'
    load_dotenv(dotenv_path=env_path)
except ImportError:
    # python-dotenv가 설치되지 않은 경우 무시
    pass

# 기본 설정
DEFAULT_OUTPUT_DIR = "output"
DEFAULT_RULES_FILE = "rules.json"

# HWPX 관련 설정
ATTR_PREFIX = "@"
TEXT_KEY = "#text"

# HWPX에서 자주 반복되는 태그들
COMMON_LIST_TAGS = [
    "hp:sec", "hp:para", "hp:run", "hp:char",
    "hp:tbl", "hp:tr", "hp:tc",
    "hp:picture", "hp:shape", "hp:object", "hp:field",
    "hp:note", "hp:footnote", "hp:endnote",
    "hp:span", "hp:list", "hp:item",
    "hp:paraPr", "hp:charPr", "hp:tblPr", "hp:cell", "hp:row",
    "hp:columns", "hp:col", "hp:lineSeg", "hp:lineseg"
]

# 참조 필드 후보 키 접미사
REF_KEYS_SUFFIXES = ("Ref", "ref", "IDRef", "IdRef", "RefId")

# 규칙 추출 관련 설정
MIN_FONT_SIZE = 8
MAX_FONT_SIZE = 72
DEFAULT_FONT_NAME = "Malgun Gothic"

# 날짜 패턴
DATE_PATTERNS = [
    r"\d{4}[-.]\d{1,2}[-.]\d{1,2}",  # YYYY-MM-DD
    r"\d{1,2}[-.]\d{1,2}[-.]\d{4}",  # MM-DD-YYYY
    r"\d{4}년\s*\d{1,2}월\s*\d{1,2}일",  # 한글 날짜
]

# AI 규칙 추출 설정
AI_RULE_EXTRACTION = {
    "enabled": os.getenv("USE_AI_EXTRACTION", "false").lower() == "true",
    "api_key": os.getenv("GMS_KEY", ""),
    "base_url": "https://gms.ssafy.io/gmsapi/api.openai.com/v1",
    "model": "gpt-4o",
    "timeout": 30,
    "max_retries": 2,
    # 규칙별 AI 검증 전략
    "validate_rules": {
        "styles": True,        # 스타일 규칙은 AI 검증
        "replacements": True,   # 치환 규칙은 AI 검증
        "font": False,         # 폰트는 코드만 (명확함)
        "layout": False,       # 레이아웃은 코드만 (명확함)
        "date_format": False,  # 날짜 형식은 코드만 (패턴 매칭)
    }
}

