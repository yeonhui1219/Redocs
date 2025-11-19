# text_preprocessor.py

import re

from typing import List

# ▸ 1) 헤더 라벨들 (수신 / 제목 / 붙임 / 끝. 등)

HEADER_LABELS: List[str] = [
    "수신",
    "참조",
    "경유",
    "제목",
    "붙임",
    "끝."
]

# AI 마크다운 초안 전처리용 헤더 키
HEADER_KEYS = ["수신", "발신", "참조", "경유", "제목", "붙임", "끝."]

def is_table_like_line(line: str) -> bool:
    """
    표 후보 줄인지 확인 (| 3개 이상)
    
    Args:
        line: 확인할 줄
        
    Returns:
        표 후보 줄이면 True
    """
    stripped = line.strip()
    # | 기호가 3개 이상이면 표로 간주
    return stripped.count("|") >= 3

def is_section_header_line(line: str) -> bool:
    """
    섹션 헤더 줄인지 확인 (번호 패턴: 1., 1.1., 3.1 등)
    
    Args:
        line: 확인할 줄
        
    Returns:
        섹션 헤더 줄이면 True
    """
    stripped = line.strip()
    # 섹션 번호 패턴: "1.", "1.1.", "3.1", "3.2" 등
    section_header_pattern = re.compile(r"^\s*(\d+(?:\.\d+)*)([.)])?\s+(.+)$")
    return bool(section_header_pattern.match(stripped))

def split_inline_paragraphs(text: str) -> str:
    """
    한 문단에 다 붙어 있는 공문/보고서 텍스트를
    '수신: ···', '제목: ···', '1. 개요', '- 불릿' 같은 패턴 기준으로
    줄을 강제로 나누어 준다.
    - 내용(문장/숫자)은 건드리지 않고, 공백 → 줄바꿈만 추가
    - 규칙 기반 AST/스타일 엔진이 먹을 수 있도록, 패턴을 '줄 맨 앞'으로 끌어오는 역할
    """
    t = text
    
    # 줄 단위로 처리하여 표/섹션 헤더 줄은 병합하지 않도록 함
    lines = t.splitlines()
    result_lines = []
    
    for i, line in enumerate(lines):
        # 표 후보 줄이면 절대 병합하지 않음
        if is_table_like_line(line):
            result_lines.append(line)
            continue
        
        # 섹션 헤더 줄이면 절대 병합하지 않음
        if is_section_header_line(line):
            result_lines.append(line)
            continue
        
        # 일반 줄은 기존 로직 적용
        result_lines.append(line)
    
    t = "\n".join(result_lines)
    
    # ---------- 1. 헤더(수신/제목/붙임/끝.) 계열 분리 ----------
    # 예: "   수신: 관계자"  → "\n\n수신: 관계자"
    # 단, 표/섹션 헤더 줄은 제외
    lines = t.splitlines()
    result_lines = []
    for i, line in enumerate(lines):
        if is_table_like_line(line) or is_section_header_line(line):
            result_lines.append(line)
            continue
        
        modified = line
        for label in HEADER_LABELS:
            # 끝. 은 뒤에 콜론이 안 붙으니 따로 처리
            if label == "끝.":
                pattern = r"\s+({label})".format(label=re.escape(label))
            else:
                pattern = r"\s+({label}\s*[:\-–—])".format(label=re.escape(label))
            modified = re.sub(pattern, r"\n\n\1", modified)
        result_lines.append(modified)
    t = "\n".join(result_lines)
    
    # ---------- 2. 섹션 번호 (1. 개요 / 2. 위원회 개요 등) ----------
    # 예: "  1. 개요" → "\n\n1. 개요"
    # - 숫자 + 점 + 공백 + 한글/영문으로 시작하는 경우
    # 단, 이미 섹션 헤더로 인식된 줄은 제외
    lines = t.splitlines()
    result_lines = []
    for line in lines:
        if is_table_like_line(line) or is_section_header_line(line):
            result_lines.append(line)
            continue
        modified = re.sub(
            r"\s+((?:\d{1,2}|[IVX]+)\.\s+[가-힣A-Za-z\(])",
            r"\n\n\1",
            line,
        )
        result_lines.append(modified)
    t = "\n".join(result_lines)
    
    # ---------- 3. 리스트/불릿 계열 ----------
    # "- 항목", "· 항목", "• 항목", "○ 항목", "● 항목" 등
    # 예: "   - 인도양:" → "\n- 인도양:"
    # 단, 표/섹션 헤더 줄은 제외
    lines = t.splitlines()
    result_lines = []
    for line in lines:
        if is_table_like_line(line) or is_section_header_line(line):
            result_lines.append(line)
            continue
        modified = re.sub(
            r"\s+([\-·•●○]\s+)",
            r"\n\1",
            line,
        )
        result_lines.append(modified)
    t = "\n".join(result_lines)
    
    # ---------- 4. 너무 많은 연속 공백 정리 (줄 안에서만) ----------
    # 줄 단위로 나눈 뒤, 각 줄 안의 연속 공백을 1~2칸 정도로만 줄임
    # (문장 내용은 그대로 두고, 보기만 살짝 정리)
    lines = t.splitlines()
    normalized_lines = []
    for line in lines:
        # 탭 → 공백
        line = line.replace("\t", " ")
        # 연속 3칸 이상 공백은 2칸으로 줄이기
        line = re.sub(r" {3,}", "  ", line)
        normalized_lines.append(line.rstrip())
    
    return "\n".join(normalized_lines)

def remove_markdown_symbols(text: str) -> str:
    """
    문장 내용은 그대로 두고, 줄 맨 앞의 마크다운/장식 기호만 제거한다.
    허용된 변경:
    - 라인 앞의 '-', '*', '+', '·', '•', '○', '●' 같은 bullet 기호 제거
    - 라인 전체가 '------', '======' 같은 구분선이면 빈 줄로
    - 라인 안의 백슬래시(\\) 제거
    내용(한글/숫자/단어)은 절대 건드리지 않는다.
    """
    lines = text.splitlines()
    out_lines = []
    
    for line in lines:
        orig = line
        
        # 1) 구분선 단독 라인 ( --- , === 등 ) → 빈 줄
        if re.fullmatch(r"\s*[-=]{3,}\s*", line):
            out_lines.append("")
            continue
        
        # 2) 줄 맨 앞 bullet 기호 제거: -, *, +, ·, •, ○, ●
        line = re.sub(r"^\s*[\-\*\+·•○●]\s+", "", line)
        
        # 3) 시작 부분의 Markdown 헤딩(#, ##, ###) 제거
        # 예: "### 제목" → "제목"
        line = re.sub(r"^\s*#{1,6}\s+", "", line)
        
        # 4) Markdown escape용 백슬래시 제거
        line = line.replace("\\", "")
        
        out_lines.append(line)
    
    return "\n".join(out_lines)

def preprocess_markdown_input(raw: str) -> str:
    """
    AI가 반환하는 Markdown 보고서를
    공문/보고서 형태로 변환하는 전처리 함수.
    
    처리 내용:
    - bold/italic (**텍스트**, *텍스트*) 제거
    - heading(#, ##, ###) 제거
    - 수신/발신/제목/붙임/끝 라벨 인식
    - 1., 1.1., 1.2. 섹션 번호 인식
    - bullet(-) 정리
    - 표/섹션 헤더 줄은 병합하지 않음
    """
    text = raw
    
    # 1) Markdown bold/italic 제거
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"_(.+?)_", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    
    # 2) heading 제거: "## 제목" -> "제목"
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    
    # 3) 줄 끝의 마크다운 강제줄바꿈 제거 (두 칸)
    text = re.sub(r" {2,}\n", "\n", text)
    
    # 줄 단위로 처리하여 표/섹션 헤더 줄은 병합하지 않도록 함
    lines = text.splitlines()
    result_lines = []
    
    for line in lines:
        # 표 후보 줄이면 절대 병합하지 않음
        if is_table_like_line(line):
            result_lines.append(line)
            continue
        
        # 섹션 헤더 줄이면 절대 병합하지 않음
        if is_section_header_line(line):
            result_lines.append(line)
            continue
        
        # 일반 줄만 처리
        modified = line
        
        # 4) 수신/발신/제목/붙임/끝 같은 header 라벨 앞에 줄바꿈 삽입
        for label in HEADER_KEYS:
            pattern = r"\s*(" + re.escape(label) + r"\s*:)"
            modified = re.sub(pattern, r"\n\1", modified)
        
        # 5) 섹션 번호 (1., 1.1., 2.1. 등) 줄 맨 앞으로 끌어내기
        modified = re.sub(
            r"\s*((?:\d+\.){1,3}\s+[가-힣A-Za-z])",
            r"\n\1",
            modified
        )
        
        # 6) bullet (-) 앞에 줄바꿈 삽입
        modified = re.sub(r"\s+(-\s+)", r"\n\1", modified)
        
        result_lines.append(modified)
    
    text = "\n".join(result_lines)
    
    # 7) 중복 줄바꿈 정리
    text = re.sub(r"\n{3,}", "\n\n", text)
    
    return text.strip()

def unescape_basic_controls(text: str) -> str:
    """
    이스케이프된 기본 제어 문자를 실제 문자로 변환.
    - \\n → 실제 줄바꿈
    - \\t → 실제 탭
    """
    if "\\n" in text:
        text = text.replace("\\n", "\n")
    if "\\t" in text:
        text = text.replace("\\t", "\t")
    return text

def pre_normalize_text(text: str) -> str:
    """
    DOCX에서 추출한 raw 텍스트에 대해:
    1) 이스케이프된 제어 문자 변환 (unescape_basic_controls)
    2) 인라인으로 붙어 있는 헤더/섹션/불릿 분리 (split_inline_paragraphs)
    3) 마크다운/장식 기호 제거 (remove_markdown_symbols)
    를 순차 적용한 결과를 반환한다.
    """
    # 이스케이프된 제어 문자 변환 (가장 먼저)
    text = unescape_basic_controls(text)
    t = split_inline_paragraphs(text)
    t = remove_markdown_symbols(t)
    return t

if __name__ == "__main__":
    # 간단 테스트용 (python text_preprocessor.py 로 실행해서 실험 가능)
    sample = (
        "해양수산부   서울특별시 중구 세종대로 94   전화: 02-1234-5678    2023년 11월 15일    "
        "수신: 관계자   제목: 제38차 국제해저지명소위원회 회의 결과 보고    "
        "1. 개요      해양수산부(장관 전재수)는 ...  "
        "2. 위원회 개요      국제해저지명소위원회(SCUFN)는 ...  "
        "3. 승인된 해저 지명      우리나라가 이번에 제안하여 승인된 지명은 다음과 같습니다.      "
        "- 인도양:        - 김정호 해산 ...      "
        "- 남극해:        - 세종 해산 ...  "
        "4. 기타 사항      이번에 6건이 국제 해저 지명으로 ...  "
        "5. 의미 및 향후 계획      특히, 우리나라가 인도양 해역에서 ...  끝."
    )
    
    print("===== RAW =====")
    print(sample)
    print("\n===== PRE NORMALIZED =====")
    print(pre_normalize_text(sample))

