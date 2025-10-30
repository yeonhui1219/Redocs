"""전역 설정"""
import os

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

