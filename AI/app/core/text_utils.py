# app/core/text_utils.py
import re, tempfile
from pathlib import Path
from typing import Optional
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt
from .config import AIDC_HOME, preprocess_markdown_input

def _looks_mojibake(s: str) -> bool:
    return any(x in s for x in ["Ã", "Â", "¼", "±", "´", "µ"])

def coerce_utf8_from_latin1(s: Optional[str]) -> Optional[str]:
    if s is None:
        return None
    try:
        if _looks_mojibake(s):
            return s.encode("latin-1", errors="ignore").decode("utf-8", errors="ignore")
    except Exception:
        pass
    return s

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

def smart_decode_bytes(b: bytes) -> str:
    for enc in ("utf-8", "cp949", "euc-kr"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("latin-1", errors="ignore")

def _read_as_text_from_upload(raw: bytes, filename: str) -> str:
    """
    업로드 파일(raw, filename)에서 텍스트 추출(.docx/.txt/기타 추정)
    
    레이어 1: 파일 특유의 문제 해결
    - DOCX 파싱
    - 인코딩 깨짐 복구
    - pre_normalize_text() (줄깨짐/공백 교정 정도)
    → 이 레이어는 "사람이 읽을 수 있는 순수 텍스트"까지만 책임.
    """
    name = (filename or "").lower()
    if name.endswith(".docx"):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "upload.docx"
            p.write_bytes(raw)
            doc = Document(str(p))
            text = "\n\n".join([para.text for para in doc.paragraphs])
            # DOCX 전처리 적용 (문단 나누기 + 마크다운 기호 제거)
            from checker.text_preprocessor import pre_normalize_text
            return pre_normalize_text(text)
    # .txt 또는 기타 바이너리 → 텍스트 추정
    text = smart_decode_bytes(raw)
    # TXT 전처리 적용 (문단 나누기 + 마크다운 기호 제거)
    from checker.text_preprocessor import pre_normalize_text
    return pre_normalize_text(text)

def extract_title_from_text(text: str) -> Optional[str]:
    """텍스트에서 '제목:' 키워드로 제목 추출"""
    lines = text.splitlines()
    for line in lines:
        line = line.strip()
        # **제목:** 형식 감지
        md_title_match = re.match(r"^\*\*제목:\*\*\s*(.+)$", line)
        if md_title_match:
            title = md_title_match.group(1).strip()
            # 마크다운 제거
            title = re.sub(r"\*\*(.+?)\*\*", r"\1", title)
            print(f"[DEBUG] 제목 추출 (마크다운): {title}")
            return title
        # 제목: 형식 감지
        if line.startswith("제목:") or line.startswith("**제목:"):
            title = re.sub(r"^\*\*?제목:\*\*?\s*", "", line).strip()
            # 마크다운 제거
            title = re.sub(r"\*\*(.+?)\*\*", r"\1", title)
            if title:
                print(f"[DEBUG] 제목 추출: {title}")
                return title
    return None

def split_title_and_summary(text: str) -> str:
    """
    '제목: xxx 요약: yyy' 같이 붙어 있는 경우
    제목과 요약을 줄바꿈으로 분리
    
    Args:
        text: 입력 텍스트
    
    Returns:
        제목과 요약이 분리된 텍스트
    """
    # 1) '제목:' + 내용 + '요약:' 패턴 찾기
    #   예: "제목: 두바이... 조사 결과 요약: 두바이..."
    pattern = r"(제목[:：]\s*)(.+?)(\s+요약[:：])"
    repl = r"\1\2\n요약:"
    return re.sub(pattern, repl, text, count=1, flags=re.DOTALL)

def split_horizontal_numbering(text: str) -> str:
    """
    '3. 조사 및 분석 내용 3.1 현황 분석' →
    '3. 조사 및 분석 내용\n3.1 현황 분석'
    
    Args:
        text: 입력 텍스트
    
    Returns:
        가로 넘버링이 분리된 텍스트
    """
    pattern = r"(\d+\.\s*[^\n]+?)\s+(?=(\d+\.\d+\s+))"
    return re.sub(pattern, r"\1\n\2", text)

def split_inline_subsection(text: str) -> str:
    """
    '. 3.2 문제점 도출' 처럼 문장 끝에 붙은 하위 번호를 줄바꿈
    
    Args:
        text: 입력 텍스트
    
    Returns:
        인라인 하위 번호가 분리된 텍스트
    """
    pattern = r"([\.!?])\s+(?=(\d+\.\d+\s+))"
    return re.sub(pattern, r"\1\n", text)

def preprocess_structure(text: str) -> str:
    """
    구조 전처리: 제목/요약 분리, 넘버링 분리
    
    Args:
        text: 입력 텍스트
    
    Returns:
        구조가 전처리된 텍스트
    """
    text = split_title_and_summary(text)
    text = split_horizontal_numbering(text)
    text = split_inline_subsection(text)
    return text

def remove_markdown(text: str) -> str:
    """
    라인 단위로 마크다운 요소만 제거하고, 개행·문단·들여쓰기는 절대 건드리지 않음.
    - 공백 압축 절대 금지
    - 개행 압축 절대 금지
    - 불릿(-, +, *) 절대 제거 금지
    - 문단 구조 보존
    """
    # 1) 라인 단위로 분리 (개행 문자는 제거되지만 나중에 복원)
    lines = text.splitlines()
    cleaned = []
    
    for line in lines:
        s = line
        
        # 0) 이스케이프된 문자 처리 (가장 먼저): \[ \] → [ ], \. → .
        s = re.sub(r'\\([\[\]])', r'\1', s)  # \[ \] → [ ]
        s = re.sub(r'\\\.', '.', s)  # \. → .
        
        # 굵게(**text**)
        s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
        
        # 기울임(*text*) - 단, 불릿 마커가 아닌 경우만
        # 불릿 마커는 라인 시작 부분의 '- ', '* ', '+ ' 패턴이므로 보존
        s = re.sub(r"(?<!\*)\*([^*\s][^*]*?[^*\s])\*(?!\*)", r"\1", s)
        s = re.sub(r"(?<!\*)\*([^*\s])\*(?!\*)", r"\1", s)
        
        # 마크다운 헤더(#) 제거
        s = re.sub(r"^#{1,6}\s*", "", s)
        
        # 구분선 처리: 하이픈, 등호, 별표 구분선
        if re.match(r"^\s*-{2,}\s*$", s):  # 하이픈 2개 이상
            s = ""
        elif re.match(r"^\s*={3,}\s*$", s):  # 등호 3개 이상
            s = ""
        elif re.match(r"^\s*\*{3,}\s*$", s):  # 별표 3개 이상
            s = ""
        elif re.match(r"^\s*\*\s*\*\s*\*\s*$", s):  # "* * *" 형식
            s = ""
        
        # 인라인 코드: `코드` → 코드
        s = re.sub(r"`([^`]+?)`", r"\1", s)
        
        # 링크: [텍스트](URL) → 텍스트
        s = re.sub(r"\[([^\]]+?)\]\([^\)]+?\)", r"\1", s)
        
        # 이미지: ![alt](URL) → alt
        s = re.sub(r"!\[([^\]]*?)\]\([^\)]+?\)", r"\1", s)
        
        cleaned.append(s)
    
    # 2) 개행은 절대 줄이지 않음 (원본 구조 그대로 유지)
    # splitlines()는 빈 줄도 보존하므로, join()으로 원본 구조 복원
    return "\n".join(cleaned)

def normalize_input_text(raw_text: str, light: bool = False) -> str:
    """
    run_auto_fix.py에 넘길 초안 텍스트를
    공문/보고서 규칙 엔진이 먹기 좋은 형태로 정규화한다.

    Args:
        raw_text: 입력 텍스트
        light: True면 최소한의 정리만 (인코딩/화이트스페이스), False면 기존 로직
    
    Returns:
        정규화된 텍스트
    """
    # 공통: 기본 정리
    # 이스케이프된 제어 문자 변환 (가장 먼저)
    text = unescape_basic_controls(raw_text)
    text = text.replace("\r\n", "\n").strip()
    
    if light:
        # light 모드: 인코딩/화이트스페이스만 정리
        return text
    
    # 기존 모드: 하위 호환성 유지
    # 레이어 2: 공문/보고서 구조 생성
    # - 개행 정리 (문단 기준으로 줄 나누기)
    # - preprocess_markdown_input() → 수신/제목/번호/불릿 구조화
    # - 제목 추출 + 상단 배치
    # - remove_markdown() → 남은 마크다운 장식 정리
    # - "수신: ... 제목: ..." 줄 분리
    # → 이 레이어가 "2단계: 마크다운 양식 제거 + 구조화"의 핵심임.

    # 공통으로 하는 일:
    # 1) 개행 정리 (윈도우 \r\n → \n, 단일 개행을 문단 기준으로 변환)
    # 2) 마크다운 보고서 → 공문형 구조화 (preprocess_markdown_input)
    #    - ## 수신, **제목:**, **1. 개요** 같은 패턴 정리
    # 3) 제목 추출 및 맨 위에 배치
    # 4) 마크다운 장식 제거 (remove_markdown)
    # 5) "수신: ... 제목: ..." 한 줄 → 두 줄로 분리
    
    # 1) 개행 정리
    # 단일 개행을 문단 간 공백 두 줄로 (이미 두 줄인 경우는 건드리지 않음)
    text = re.sub(r"(?<!\n)\n(?!\n)", "\n\n", text)

    # 2) 마크다운/공문 전처리 (수신/제목/섹션/불릿 구조화)
    text = preprocess_markdown_input(text)

    # 2-1) 구조 전처리: 제목/요약 분리, 넘버링 분리
    text = preprocess_structure(text)

    # 3) 제목 추출
    extracted_title = extract_title_from_text(text)
    if extracted_title:
        print(f"[DEBUG] 추출된 제목: {extracted_title}")
        title_line = f"{extracted_title}\n\n"

        # 이미 있는 '제목:' 라인(굵게 포함)을 제거
        text = re.sub(
            r"^\s*\*\*?제목:\*\*?\s*.*?\n",
            "",
            text,
            flags=re.MULTILINE,
        )
        text = title_line + text

    # 4) 마크다운 장식 제거 (굵게/이탤릭/헤딩 기호 등)
    text = remove_markdown(text)
    print(f"[DEBUG] 마크다운 제거 완료")

    # 5) "수신: ...   제목: ..." 한 줄을 두 줄로 쪼개기
    text = re.sub(
        r"^수신:\s*([^\n]+?)\s+제목:\s*",
        r"수신: \1\n제목: ",
        text,
        flags=re.MULTILINE,
    )

    # 디버깅: 전처리 결과 확인
    print(f"[DEBUG] normalize_input_text 출력 (처음 300자):\n{text[:300]}")
    
    return text.strip()

def set_korean_normal_style(doc: Document, font_name: str = "맑은 고딕", size_pt: int = 11):
    style = doc.styles["Normal"]
    style.font.name = font_name
    style.font.size = Pt(size_pt)
    r = style.element.rPr
    if r is None:
        r = style.element._add_rPr()  # type: ignore
    rFonts = r.rFonts
    if rFonts is None:
        rFonts = r._add_rPr().rFonts  # type: ignore
    rFonts.set(qn("w:eastAsia"), font_name)

def txt_to_docx_bytes(text: str) -> bytes:
    doc = Document()
    set_korean_normal_style(doc, "맑은 고딕", 11)
    for para in [p for p in text.split("\n\n") if p.strip()]:
        doc.add_paragraph(para)
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "out.docx"
        doc.save(str(out))
        return out.read_bytes()

