# -*- coding: utf-8 -*-
# checker/planner.py
from __future__ import annotations
import os, json, re, time, typing as T
from dataclasses import dataclass, asdict

# ──────────────────────────────────────────────────────────────────────────────
# 0) 허용 액션(화이트리스트)
# ──────────────────────────────────────────────────────────────────────────────
ALLOWED_ACTIONS: list[str] = [
    "promote_heading",
    # "apply_numbering",  # 일단 비활성화: 번호 중복 문제 방지
    "set_paragraph_style",
    "set_font",
    "set_font_size",
    "set_font_color",  # 제목 색상 검정 강제용
    "set_bold",  # 제목 굵기 적용용
    "set_alignment",  # 문단 정렬 (문서 제목 중앙 정렬용)
    "set_indent",  # 들여쓰기 (level 기반)
    "set_line_spacing",
    "set_paragraph_spacing",  # 문단 앞뒤 간격
    "set_first_line_indent",  # 첫 줄 들여쓰기
    "normalize_spacing",
    "normalize_date",
    "set_margins",
]

# ──────────────────────────────────────────────────────────────────────────────
# 1) 간단 스키마 (pydantic 없어도 동작하도록 dataclass 사용)
# ──────────────────────────────────────────────────────────────────────────────
@dataclass
class EditOp:
    target: str
    action: str
    value: T.Any | None = None
    rationale: str | None = None

@dataclass
class EditPlan:
    plan_version: str
    ops: list[EditOp]
    constraints: dict[str, T.Any]

    def to_dict(self) -> dict:
        return {
            "plan_version": self.plan_version,
            "ops": [asdict(op) for op in self.ops],
            "constraints": self.constraints,
        }

# ──────────────────────────────────────────────────────────────────────────────
# 2) 규칙 요약: rules.json → Planner용 Target Spec 축약
#    (너의 rules 구조 키에 맞춰 필요한 최소 키만 추출)
# ──────────────────────────────────────────────────────────────────────────────
def build_target_spec(rules: dict, meta: dict | None = None) -> dict:
    meta = meta or {}
    # 존재하지 않는 경우를 대비한 폴백 처리
    typography = rules.get("typography", {})
    title = typography.get("title", {})
    body = typography.get("body", {})

    # line_spacing 추출 (여러 경로 확인)
    line_spacing_pct = (
        typography.get("line_spacing", {}).get("percentage")  # typography.line_spacing.percentage
        or rules.get("line_spacing", {}).get("percentage")  # line_spacing.percentage
        or rules.get("paragraph", {}).get("line_spacing_percent")  # paragraph.line_spacing_percent
        or 160
    )

    # margins 추출 (layout_settings.margins_mm 우선)
    margins_default = {"top_mm": 20, "bottom_mm": 15, "left_mm": 25, "right_mm": 25}
    margins = rules.get("margins", {})
    layout_settings = rules.get("layout_settings", {})
    if layout_settings.get("margins_mm"):
        # layout_settings.margins_mm이 있으면 우선 사용
        margins_mm = layout_settings["margins_mm"]
        margins = {
            "top_mm": margins_mm.get("top", margins_default["top_mm"]),
            "bottom_mm": margins_mm.get("bottom", margins_default["bottom_mm"]),
            "left_mm": margins_mm.get("left", margins_default["left_mm"]),
            "right_mm": margins_mm.get("right", margins_default["right_mm"]),
        }
    elif not margins:
        margins = margins_default

    # styles 사전 (새로 추가)
    styles = rules.get("styles", {})
    if not styles:
        # 기본 스타일 사전
        styles = {
            "title": {
                "font": "맑은 고딕",
                "size": 18,
                "bold": True,
                "align": "center"
            },
            "heading1": {
                "font": "맑은 고딕 Bold",
                "size": 16,
                "bold": True,
                "indent_level": 0
            },
            "heading2": {
                "font": "맑은 고딕 Bold",
                "size": 14,
                "bold": True,
                "indent_level": 1
            },
            "heading3": {
                "font": "맑은 고딕 Bold",
                "size": 12,
                "bold": True,
                "indent_level": 2
            },
            "body": {
                "font": "맑은 고딕",
                "size": 11,
                "bold": False,
                "line_spacing": 160
            },
            "bullet": {
                "font": "맑은 고딕",
                "size": 11,
                "indent_level": 1
            },
            "sub_bullet": {
                "font": "맑은 고딕",
                "size": 11,
                "indent_level": 2
            }
        }

    spec = {
        "typography": {
            "title": {
                "font": title.get("font") or title.get("font_name") or "맑은 고딕 Bold",
                "size_pt": (
                    title.get("size_pt")[0] if isinstance(title.get("size_pt"), list) and title.get("size_pt")
                    else title.get("size_pt") if isinstance(title.get("size_pt"), (int, float))
                    else 16
                ),
            },
            "body": {
                "font": body.get("font") or body.get("font_name") or "맑은 고딕",
                "size_pt": body.get("size_pt") or 11,
            },
            "line_spacing": {
                "percentage": line_spacing_pct
            }
        },
        "styles": styles,  # 스타일 사전 추가
        "line_spacing": {
            "percentage": line_spacing_pct
        },
        "margins": margins,
        "layout_settings": layout_settings,  # layout_settings 전체 포함 (paragraph_spacing, indent, table_spacing 등)
        "numbering": {
            "levels": rules.get("numbering", {}).get("levels", ["1.", "가.", "1)", "가)"])
        },
        "patterns": {
            "date": rules.get("patterns", {}).get("date", {}).get("canonical", "YYYY년 M월 D일")
        },
        "meta": {
            "doc_type": meta.get("doc_type"),
            "company": meta.get("company"),
        },
    }
    return spec

# ──────────────────────────────────────────────────────────────────────────────
# 3) 텍스트 → 아주 간단한 AST (문단 리스트만이라도)
#    DOCX AST가 아직 없더라도 우선 이렇게 시작 가능
#    제목/번호/표 태그 추가
# ──────────────────────────────────────────────────────────────────────────────
# 제목 패턴: "1. 1. 조사 개요" 같은 형식 (앞 공백 허용)
HEADING_RX = re.compile(r"^\s*(\d+(\.\d+)*\s+.+)")
# 섹션 제목 패턴: "1.", "2." 등 (단일 번호, 앞 공백 허용)
SECTION_TITLE_RX = re.compile(r"^\s*(\d+)\.\s+(.+)$")
# 하위 섹션 제목 패턴: "1.1", "1.2" 등 (앞 공백 허용)
SUBSECTION_TITLE_RX = re.compile(r"^\s*(\d+)\.(\d+)\s+(.+)$")
# 마크다운 제목 패턴: "**제목:**" 또는 "**1. 제목**" 형식
MARKDOWN_TITLE_RX = re.compile(r"^\*\*(.+?):\*\*\s*$")  # **제목:**
MARKDOWN_SECTION_RX = re.compile(r"^\*\*(\d+)\.\s+(.+?)\*\*\s*$")  # **1. 제목**
MARKDOWN_SUBSECTION_RX = re.compile(r"^\*\*(\d+)\.(\d+)\s+(.+?)\*\*\s*$")  # **1.1 제목**
# 마크다운 헤더 패턴: "# 제목", "## 제목" 등
MARKDOWN_HEADER_RX = re.compile(r"^(#{1,6})\s+(.+)$")
# 리스트 패턴: "- 항목", "1)", "가)" 등 (앞 공백 허용)
LIST_RX = re.compile(r"^\s*([-•·]|\d+\)|[가-힣]\))\s+")
# 불릿 패턴 레벨 1: "·", "•" 등 (앞 공백 허용) - 항상 bullet_item
BULLET_L1_RX = re.compile(r"^\s*[·•]\s+")
# 불릿 패턴 레벨 2: "o" (앞 공백 허용) - 항상 bullet_subitem
BULLET_L2_RX = re.compile(r"^\s*o\s+")
# 하위 호환을 위한 기존 패턴 (deprecated, BULLET_L1_RX 사용 권장)
BULLET_RX = BULLET_L1_RX
SUB_BULLET_RX = BULLET_L2_RX
# Setext 스타일 제목: "제목 ============"
SETEXT_TITLE_RX = re.compile(r"^(.+?)\s*={3,}\s*$")
# 공문 헤더 라벨: "수신 --", "제목 --", "붙임 --", "끝. --" (뒤에 내용이 있을 수도 있음)
HEADER_LABEL_RX = re.compile(r"^(수신|제목|붙임|끝\.)\s*--\s*(.*)$")
# 섹션 제목 + 구분선: "1. 서론 ------"
SECTION_TITLE_UNDERLINE_RX = re.compile(r"^\s*(\d+)\.\s+(.+?)\s*-{2,}\s*$")
# 표 패턴: 표 문자 포함
TABLE_HINT_RX = re.compile(r"[│┼┬┴┤┌┐└┘]|(\s*\|\s*.+\s*\|\s*)")
# 날짜 패턴: "2020. 12. 22." 또는 "2020/ 12/ 22." 형식
DATE_RX = re.compile(r"^\d{4}[\./]\s*\d{1,2}[\./]\s*\d{1,2}\.")
# 날짜만 있는 패턴 (기관명 없음)
DATE_ONLY_RX = re.compile(r"^\d{4}[\./]\s*\d{1,2}[\./]\s*\d{1,2}\.\s*$")
# 메타 정보 패턴: 날짜 + 기관명 등 (예: "2020. 12. 22. 미디어운영팀")
META_RX = re.compile(r"^\d{4}[\./]\s*\d{1,2}[\./]\s*\d{1,2}\.\s+(.+)$")
# 라벨 패턴: 짧은 줄 + 콜론으로 끝남 (예: "조사 개요 :")
LABEL_RX = re.compile(r"^.{1,20}:\s*$")
# 섹션 마커 패턴: "<설문 결과>", "<개선사항>" 등
SECTION_MARKER_RX = re.compile(r"^<[^>]+>\s*$")
# 한글 소절 패턴: "가.", "나.", "다." 등 (앞 공백 허용)
KOREAN_SUBSECTION_RX = re.compile(r"^\s*[가-힣]\.\s+(.+)$")

def classify_kind(line: str, index: int = 0, prev_kind: str = "") -> str:
    """
    문단 종류 분류 (세분화된 역할 태깅):
    - header_date: 날짜만 있는 경우
    - header_department: 날짜 + 기관명
    - title: 문서 제목 (전체 조사 보고서)
    - section_title: 섹션 제목 (1., 2., 3.)
    - subsection_title: 하위 섹션 제목 (1.1, 1.2, 가., 나.)
    - bullet_item: 불릿 항목 (-, •)
    - bullet_subitem: 하위 불릿 항목 (들여쓰기된 불릿)
    - section_marker: 섹션 마커 (<설문 결과>, <개선사항>)
    - body: 본문
    
    Args:
        line: 문단 텍스트 (마크다운이 이미 제거된 상태)
        index: 문단 인덱스 (위치 기반 힌트용)
        prev_kind: 이전 문단의 kind (날짜 다음에 오는 줄을 제목으로 감지하기 위함)
    
    Note:
        마크다운은 to_ast_from_text()에서 먼저 제거되므로,
        이 함수에서는 일반 패턴 매칭만 사용합니다.
    """
    s = line.strip()
    if not s:
        return "empty"
    
    # 0) 공문 헤더 라벨 처리 (가장 먼저 처리)
    # "수신 --", "제목 --", "붙임 --", "끝. --" 등
    m_hdr = HEADER_LABEL_RX.match(s)
    if m_hdr:
        label = m_hdr.group(1)
        if label == "제목":
            return "subject_label"  # 본문 스타일, 다음 줄이 doc_subject
        elif label == "수신":
            return "receiver_label"
        elif label == "붙임":
            return "attachment_label"
        elif label.startswith("끝"):
            return "footer_label"
    
    # 0-1) 공문 헤더 라벨 처리 (콜론 형식은 normalize_markdown_lines에서 이미 분리됨)
    # "수신", "제목", "참조" 라벨만 남은 상태
    if s == "수신":
        return "receiver_label"
    if s == "참조":
        return "body"  # 참조는 body 스타일
    if s == "제목":
        return "subject_label"  # 제목 라벨, 다음 줄이 doc_subject
    
    # 표 감지
    if TABLE_HINT_RX.search(s):
        return "table_row"
    
    # 섹션 마커: "<설문 결과>", "<개선사항>" 등
    if SECTION_MARKER_RX.match(s):
        return "section_marker"
    
    # 날짜만 있는 경우 (기관명 없음)
    if DATE_ONLY_RX.match(s):
        return "header_date"
    
    # 날짜 + 기관명 (예: "2020. 12. 22. 미디어운영팀")
    meta_match = META_RX.match(s)
    if meta_match:
        return "header_department"
    
    # 날짜 패턴이 있지만 위에서 매칭 안 된 경우
    if DATE_RX.match(s):
        return "header_date"
    
    # 날짜(header_date/header_department) 다음에 오는 첫 번째 의미 있는 줄은 문서 제목
    if prev_kind in ("header_date", "header_department", "meta") and index > 0:
        # 날짜 다음 줄이 짧고(5-30자), 번호나 리스트가 아니면 문서 제목
        if 5 <= len(s) <= 30 and not HEADING_RX.match(s) and not LIST_RX.match(s) and not s.startswith("□"):
            print(f"[DEBUG] 제목 감지: '{s}' (prev_kind={prev_kind}, index={index})")
            return "title"  # 문서 제목
    
    # 하위 섹션 제목: "1.1", "1.2" 등
    if SUBSECTION_TITLE_RX.match(s):
        return "subsection_title"
    
    # 한글 소절: "가.", "나.", "다." 등
    if KOREAN_SUBSECTION_RX.match(s):
        return "subsection_title"
    
    # 섹션 제목: "1.", "2.", "3." 등 (단일 번호)
    if SECTION_TITLE_RX.match(s):
        return "section_title"
    
    # 소제목 블럭: "□"로 시작 (중간 요약 heading)
    if s.startswith("□"):
        return "subsection_title"  # section_marker로도 볼 수 있지만 subsection_title로 분류
    
    # 라벨 패턴: 짧은 줄 + 콜론으로 끝남 (예: "조사 개요 :")
    if LABEL_RX.match(s):
        return "subsection_title"
    
    # 불릿 패턴 레벨 1: "·", "•" 등 (앞 공백 허용) - 항상 bullet_item
    if BULLET_L1_RX.match(line):  # strip() 전 원본 라인 사용
        # 이전 줄이 subject_label이면 doc_subject로 분류
        if prev_kind == "subject_label":
            return "doc_subject"
        # 기호 기반으로 항상 bullet_item (공백 개수 무관)
        return "bullet_item"
    
    # 불릿 패턴 레벨 2: "o" (앞 공백 허용) - 항상 bullet_subitem
    if BULLET_L2_RX.match(line):  # strip() 전 원본 라인 사용
        return "bullet_subitem"
    
    # 리스트: "-", "1)", "가)" 등으로 시작 (앞 공백 허용)
    # strip() 후에도 원본 라인에서 앞 공백을 확인하기 위해 line을 직접 사용
    list_match = LIST_RX.match(line)  # strip() 전 원본 라인 사용
    if list_match:
        # 들여쓰기로 하위 불릿 판단 (간단히 이전이 bullet이면 sub_bullet)
        if prev_kind in ("bullet_item", "bullet_subitem"):
            return "bullet_subitem"
        return "bullet_item"
    
    # 최상단 제목 감지 (Setext 스타일 처리 결과 또는 첫 줄)
    if index == 0:
        # "보고서", "안내", "공지" 등이 포함된 짧은 줄은 제목으로 간주
        if 4 <= len(s) <= 50 and ("보고서" in s or "안내" in s or "공지" in s or "계획" in s or "결과" in s):
            return "title"
        # 첫 줄이 짧고 마침표 없으면 제목 후보
        if 4 <= len(s) <= 30 and not s.endswith(".") and not s.endswith("다."):
            # 공문 헤더 라벨이 아닌 경우만 제목으로
            if s not in ("수신", "제목", "참조", "붙임") and not s.startswith("끝"):
                return "title"
    
    # 길이/형태 기반 힌트: 짧은 줄(5-20자) + 마침표 없음 → 제목/소제목 가능성
    # 단, 공문 헤더(수신/참조/제목)는 이미 위에서 처리했으므로 여기서는 제외
    if 5 <= len(s) <= 20 and not s.endswith(".") and not s.endswith("다."):
        # 그 외는 소제목 후보
        return "subsection_title"
    
    # 그 외는 본문
    return "body"

def to_ast_from_text(text: str, llm_complete: T.Callable[[str, str], str] | None = None) -> dict:
    """텍스트를 AST로 변환 (제목/번호/표 태그 포함, index 필드 추가, 날짜 정규화)"""
    
    # 전처리 함수: 마크다운 정규화 및 구조 분리
    def normalize_markdown_lines(lines: list[str]) -> list[str]:
        """
        마크다운 기호 제거 및 구조 분리
        - Setext 스타일 제목 처리
        - 섹션 제목과 본문 분리
        - 이스케이프 문자 처리
        - 공문 헤더 라벨 처리
        """
        new_lines: list[str] = []
        
        for line in lines:
            s = line.rstrip()
            
            # 0) 이스케이프된 문자 처리 (가장 먼저): \[ \] → [ ], \. → .
            s = re.sub(r'\\([\[\]])', r'\1', s)  # \[ \] → [ ]
            s = re.sub(r'\\\.', '.', s)  # \. → .
            
            # 1) 최상단 제목 라인 ("제목 =======") → 장식 제거
            m_setext = SETEXT_TITLE_RX.match(s)
            if m_setext:
                new_lines.append(m_setext.group(1).strip())
                continue
            
            # 2) 공문 헤더 라벨: "수신 --  · [..]" / "제목 --  · [..]" / "붙임 -- · 없음" / "끝. -- · ..."
            m_hdr = HEADER_LABEL_RX.match(s)
            if m_hdr:
                label = m_hdr.group(1)
                rest = m_hdr.group(2).strip() if m_hdr.lastindex >= 2 else ""
                # 라벨 줄
                new_lines.append(label)
                # 뒤에 붙어 있던 bullet/내용은 다음 줄로 분리
                if rest:
                    new_lines.append(rest)
                continue
            
            # 2-1) 공문 헤더 라벨 (콜론 형식): "수신: ..." / "제목: ..." / "참조: ..."
            if s.startswith("수신:"):
                receiver = s.replace("수신:", "").strip()
                new_lines.append("수신")  # 라벨
                if receiver:
                    new_lines.append(receiver)  # 수신자
                continue
            
            if s.startswith("제목:"):
                actual_title = s.replace("제목:", "").strip()
                new_lines.append("제목")  # 라벨
                if actual_title:
                    new_lines.append(actual_title)  # 실제 제목
                continue
            
            if s.startswith("참조:"):
                ref = s.replace("참조:", "").strip()
                new_lines.append("참조")  # 라벨
                if ref:
                    new_lines.append(ref)  # 참조자
                continue
            
            # 3) "1. 서론 ------  본문..." → "1. 서론" / "본문..." 두 줄로 분리
            # (이스케이프된 점은 이미 위에서 처리됨)
            section_with_content = re.match(r'^\s*(\d+)\.\s+([^-\n]+?)(?:\s*-{2,}\s*)?(.*)$', s)
            if section_with_content:
                num = section_with_content.group(1)
                title = section_with_content.group(2).strip()
                tail = section_with_content.group(3).strip() if section_with_content.lastindex >= 3 else ""
                new_lines.append(f"{num}. {title}")  # 섹션 제목
                if tail:
                    new_lines.append(tail)  # 같은 줄에 있던 본문
                continue
            
            # 4) "2. 재료 ------" (본문 없는 섹션) → "2. 재료"
            # (이스케이프된 점은 이미 위에서 처리됨)
            # 끝의 ----- 제거
            s = re.sub(r'\s*-{2,}\s*$', '', s)
            
            new_lines.append(s)
        
        return new_lines
    
    # 마크다운 제거 함수 (전체 텍스트에 먼저 적용)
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
    
    # 전체 텍스트에 먼저 마크다운 제거 적용 (마크다운 제거 후 패턴 매칭)
    text = remove_markdown(text)
    
    # 전처리: 마크다운 정규화 및 구조 분리 (이미 마크다운 제거된 상태)
    lines = text.splitlines()
    lines = normalize_markdown_lines(lines)
    text = "\n".join(lines)
    
    raw_paras = [p.rstrip() for p in text.splitlines()]
    sections = []
    
    # 빈 줄을 제외한 실제 문단 인덱스 추적
    actual_index = 0
    prev_kind = ""  # 이전 문단의 kind 추적 (날짜 다음 줄을 제목으로 감지하기 위함)
    last_section_title = ""  # 마지막 섹션 제목 저장 (조리 방법 하위 단계 감지용)
    
    # 날짜 정규화 함수 (YYYY. M. D. 형식으로 통일)
    def normalize_date_text(text: str) -> str:
        """날짜 형식을 YYYY. M. D.로 정규화"""
        # / → . 변환
        text = re.sub(r"(\d{4})/\s*(\d{1,2})/\s*(\d{1,2})", r"\1. \2. \3", text)
        # 점 형식 정규화 (공백 일관성)
        text = re.sub(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})(?!\.)", r"\1. \2. \3.", text)
        text = re.sub(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", r"\1. \2. \3.", text)
        # 중복 점 제거
        text = re.sub(r"\.(\d)\.(\d)\.", r".\1\2.", text)
        return text
    
    # GPT 기반 라인 단위 'kind classifier' - 모든 줄을 GPT로 분류
    all_lines = []  # 모든 줄 수집 (index, text)
    
    for p in raw_paras:
        if not p.strip():
            continue  # 빈 줄은 제외
        
        all_lines.append({
            "index": actual_index,
            "text": p.strip(),
        })
        actual_index += 1
    
    # GPT로 모든 줄 분류
    if all_lines and llm_complete:
        try:
            print(f"[GPT] 모든 줄({len(all_lines)}개)을 GPT로 분류 시작")
            llm_results = _classify_all_lines_with_llm(all_lines, llm_complete)
            
            # GPT 결과를 sections에 반영
            for result in llm_results:
                idx = result["index"]
                gpt_kind = result["kind"]
                # GPT가 텍스트를 반환하지 않으면 원본 텍스트 사용
                text = result.get("text", "")
                if not text:
                    # all_lines에서 원본 텍스트 찾기
                    for line in all_lines:
                        if line["index"] == idx:
                            text = line["text"]
                            break
                
                # GPT kind를 내부 kind로 매핑
                mapped_kind = _map_gpt_kind_to_internal(gpt_kind)
                
                # 날짜 관련 kind인 경우 날짜 정규화 적용
                normalized_text = text
                if mapped_kind in ("header_date", "header_department"):
                    normalized_text = normalize_date_text(normalized_text)
                
                sections.append({
                    "type": "paragraph",
                    "kind": mapped_kind,
                    "text": normalized_text,
                    "index": idx,
                })
            
            print(f"[GPT] GPT 분류 완료: {len(sections)}개 문단")
        except Exception as e:
            print(f"[GPT] GPT 분류 실패: {e}, 규칙 기반 fallback 사용")
            # GPT 실패 시 규칙 기반 fallback
            for line in all_lines:
                kind = classify_kind(line["text"], index=line["index"], prev_kind=prev_kind)
                if kind == "empty":
                    continue
                
                normalized_text = line["text"]
                if kind in ("header_date", "header_department"):
                    normalized_text = normalize_date_text(normalized_text)
                
                sections.append({
                    "type": "paragraph",
                    "kind": kind,
                    "text": normalized_text,
                    "index": line["index"],
                })
                prev_kind = kind
    else:
        # GPT가 없으면 규칙 기반 fallback
        print("[GPT] GPT 함수가 없어 규칙 기반 분류 사용")
        for line in all_lines:
            kind = classify_kind(line["text"], index=line["index"], prev_kind=prev_kind)
            if kind == "empty":
                continue
            
            normalized_text = line["text"]
            if kind in ("header_date", "header_department"):
                normalized_text = normalize_date_text(normalized_text)
            
            sections.append({
                "type": "paragraph",
                "kind": kind,
                "text": normalized_text,
                "index": line["index"],
            })
            prev_kind = kind
    
    return {"sections": sections}

# ──────────────────────────────────────────────────────────────────────────────
# 4) LLM 호출 래퍼 (GMS 프록시/OPENAI 직접 호출 둘 중 하나 자동 선택)
#    run_auto_fix.py에 이미 GMS 사용 중이라면 이걸 그대로 써도 되고,
#    외부에서 콜백(llm_complete)로 주입해도 된다.
# ──────────────────────────────────────────────────────────────────────────────
def _gms_complete(system: str, user: str) -> str:
    """
    GMS 프록시를 통해 OpenAI Chat Completions 호춣.
    응답은 content(string)만 반환.
    """
    import requests
    GMS_URL = os.getenv("GMS_URL")
    GMS_KEY = os.getenv("GMS_KEY")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    if not GMS_URL or not GMS_KEY:
        raise RuntimeError("GMS_URL/GMS_KEY 가 .env에 필요합니다.")

    payload = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    headers = {
        "Authorization": f"Bearer {GMS_KEY}",
        "Content-Type": "application/json",
    }
    r = requests.post(GMS_URL, json=payload, headers=headers, timeout=180)
    r.raise_for_status()
    data = r.json()
    return data["choices"][0]["message"]["content"]

def _openai_complete(system: str, user: str) -> str:
    """
    OpenAI 직통 호출(환경에 따라 미사용). GMS를 쓰고 있다면 필요 없음.
    """
    from openai import OpenAI
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    resp = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[{"role":"system","content":system},{"role":"user","content":user}],
    )
    return resp.choices[0].message.content

def default_llm_complete(system: str, user: str) -> str:
    # GMS가 있으면 GMS 우선, 없으면 OpenAI
    if os.getenv("GMS_URL") and os.getenv("GMS_KEY"):
        return _gms_complete(system, user)
    return _openai_complete(system, user)

def _classify_all_lines_with_llm(
    all_lines: list[dict],
    llm_complete: T.Callable[[str, str], str]
) -> list[dict]:
    """
    모든 줄을 GPT에게 질의하여 kind를 판단 (GPT 기반 Sentence Classifier).
    
    Args:
        all_lines: [{"index": int, "text": str}, ...]
        llm_complete: LLM 호출 함수
    
    Returns:
        [{"index": int, "kind": str, "text": str}, ...]  # kind: title, receiver, sender, heading1, heading2, bullet1, bullet2, body, attachment, closing
    """
    if not all_lines:
        return []
    
    # 여러 줄을 한 번에 질의 (효율성) - 배치 처리
    lines_text = "\n".join([
        f"{i+1}. {line['text'][:300]}"  # 각 줄 최대 300자
        for i, line in enumerate(all_lines)
    ])
    
    system_prompt = """너는 문서 구조 분석 전문가입니다.
아래 문서의 각 줄이 어떤 구조적 역할인지 분석해줘.
문장 내용을 변경하지 말고 라벨만 판단하세요.
판단 기준은 형태뿐 아니라 문맥도 고려할 것.

가능한 라벨:
- title: 문서 제목 또는 주요 섹션 제목
- receiver: 수신자 정보
- sender: 발신자 정보
- heading1: 1단계 제목 (예: "1. 개요", "2. 조사 방법")
- heading2: 2단계 제목 (예: "1.1 배경", "가. 목적")
- bullet1: 1단계 불릿 포인트 또는 리스트 항목 (예: "- 항목", "· 항목")
- bullet2: 2단계 불릿 포인트 또는 하위 리스트 항목 (들여쓰기된 불릿)
- body: 일반 본문
- attachment: 붙임 정보
- closing: 끝, 마무리 문구

반드시 아래 JSON 형식으로만 답하세요:
{
  "results": [
    {"line": 1, "kind": "title", "text": "원본 텍스트"},
    {"line": 2, "kind": "receiver", "text": "원본 텍스트"},
    ...
  ]
}"""

    user_prompt = f"아래 문서의 각 줄 역할을 판단해주세요:\n\n{lines_text}"
    
    try:
        response = llm_complete(system_prompt, user_prompt)
        # JSON 파싱
        import json
        result_data = json.loads(response)
        results = result_data.get("results", [])
        
        # 결과를 all_lines의 index와 매핑
        llm_results = []
        for i, result in enumerate(results):
            if i < len(all_lines):
                llm_results.append({
                    "index": all_lines[i]["index"],
                    "kind": result.get("kind", "body"),
                    "text": result.get("text", all_lines[i]["text"]),  # GPT가 텍스트를 반환하면 사용, 없으면 원본 사용
                })
        return llm_results
    except Exception as e:
        print(f"[GPT] 모든 줄 분류 실패: {e}, 기본값(body) 사용")
        # 실패 시 기본값 반환
        return [
            {"index": line["index"], "kind": "body", "text": line["text"]}
            for line in all_lines
        ]

def _map_gpt_kind_to_internal(gpt_kind: str) -> str:
    """
    GPT가 반환한 kind를 내부 kind로 매핑.
    
    Args:
        gpt_kind: GPT가 반환한 라벨 (title, receiver, sender, heading1, heading2, bullet1, bullet2, body, attachment, closing)
    
    Returns:
        내부 kind (title, receiver_label, sender_label, section_title, subsection_title, bullet_item, bullet_subitem, body, attachment_label, footer_label)
    """
    mapping = {
        "title": "title",
        "receiver": "receiver_label",
        "sender": "sender_label",
        "heading1": "section_title",
        "heading2": "subsection_title",
        "bullet1": "bullet_item",
        "bullet2": "bullet_subitem",
        "body": "body",
        "attachment": "attachment_label",
        "closing": "footer_label",
    }
    return mapping.get(gpt_kind, "body")  # 알 수 없는 kind는 body로 fallback

# ──────────────────────────────────────────────────────────────────────────────
# 5) 프롬프트(Planner)
# ──────────────────────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """너는 공문서 형식 Planner다. 출력은 반드시 JSON(Edit Plan)만.
- 타깃 경로 문법: paragraph[i], heading[i], list[level=n], table[i], table[i].row[j]
- 허용 action: {allowed_actions}
- 각 op는 target/action/value/rationale를 포함한다.
- 애매하면 구체 규칙 우선. rationale에는 rules 키 경로를 남긴다.
- 실행은 하지 않는다. '계획'만 생성한다.
"""

USER_PROMPT = """[문서 AST]
{ast_excerpt}

[규칙 Target Spec]
{target_spec}

요구:
- 제목/본문/줄간격/여백/번호/날짜/표(헤더/병합) 위반을 찾아 ops로 계획을 만들어라.
- 긴 문서는 섹션별로 나눠 계획해도 좋지만, 최종 응답은 하나의 JSON에 합쳐서 반환.
- JSON 외 텍스트 금지.
"""

# ──────────────────────────────────────────────────────────────────────────────
# 6) JSON 블록만 추출 (모델이 여담을 붙였을 때 대비)
# ──────────────────────────────────────────────────────────────────────────────
_JSON_RE = re.compile(r"\{[\s\S]*\}\s*$")

def _extract_json_block(s: str) -> str:
    m = _JSON_RE.search(s)
    return m.group(0) if m else s  # 못 찾으면 원문 반환(나중에 json.loads에서 에러)

# ──────────────────────────────────────────────────────────────────────────────
# 6-1) 순수 규칙 기반 EditOp 생성 (LLM 없음)
# ──────────────────────────────────────────────────────────────────────────────
def _plan_with_rules(ast: dict, spec: dict, rules: dict) -> list[EditOp]:
    """
    AST와 규칙 spec을 기반으로 순수 규칙 엔진으로 EditOp 리스트 생성.
    LLM 없이 동작.
    """
    ops: list[EditOp] = []
    
    # 1) 규칙 스펙에서 형식 정보 꺼내기
    typography = spec.get("typography", {})
    body = typography.get("body", {})
    title = typography.get("title", {})  # 제목/소제목 스타일 재활성화
    # numbering은 일단 비활성화 (번호 중복 문제 방지)
    # numbering = spec.get("numbering", {})
    line = spec.get("line_spacing", {})
    margins = spec.get("margins", {})
    date_format = spec.get("patterns", {}).get("date", "YYYY. M. D.")  # 날짜 형식 추출
    layout_settings = spec.get("layout_settings", {})
    
    # 2) 전체 문단 공통: 본문 폰트/크기/줄간격
    if body.get("font"):
        ops.append(EditOp(
            target="paragraph[*]",
            action="set_font",
            value=body["font"],
            rationale="rules.typography.body.font",
        ))
    if body.get("size_pt"):
        ops.append(EditOp(
            target="paragraph[*]",
            action="set_font_size",
            value=body["size_pt"],
            rationale="rules.typography.body.size_pt",
        ))
    if line.get("percentage"):
        ops.append(EditOp(
            target="paragraph[*]",
            action="set_line_spacing",
            value=line["percentage"],
            rationale="rules.line_spacing.percentage",
        ))
    
    # 기본 문단 스타일 (Word 기본 스타일: Normal)
    ops.append(EditOp(
        target="paragraph[*]",
        action="set_paragraph_style",
        value="Normal",
        rationale="rules.default_paragraph_style",
    ))
    
    # 3) 여백
    if margins:
        ops.append(EditOp(
            target="document",
            action="set_margins",
            value=margins,
            rationale="rules.margins",
        ))
    
    # 4) 스타일 사전 가져오기
    styles = spec.get("styles", {})
    
    # 5) AST 태그 기반으로 제목/소제목/본문 스타일 매핑 (스타일 사전 기반)
    sections = ast.get("sections", [])
    for sec in sections:
        idx = sec.get("index", 0)  # AST의 index 필드 사용
        kind = sec.get("kind", "body")
        
        # kind → style_name 매핑
        style_name = None
        if kind in ("title", "doc_subject"):  # doc_subject도 title 스타일 적용
            style_name = "title"
        elif kind == "section_title":
            style_name = "heading1"
        elif kind in ("subsection_title", "step_title"):  # step_title도 heading2 스타일
            style_name = "heading2"
        elif kind == "section_marker":
            style_name = "heading3"  # <설문 결과> 같은 섹션 마커는 heading3
        elif kind == "bullet_item":
            style_name = "bullet"
        elif kind == "bullet_subitem":
            style_name = "sub_bullet"
        elif kind in ("body", "header_date", "header_department", "subject_label", "receiver_label", "sender_label", "attachment_label", "footer_label", "summary", "meta_key_value", "labeled"):
            style_name = "body"  # 모든 헤더 라벨, 요약, 메타, labeled도 body 스타일 사용
        elif kind == "table":
            # 테이블은 스타일 적용 생략 (렌더링에서 처리)
            continue
        
        # 스타일 사전 기반으로 EditOp 생성
        if style_name and style_name in styles:
            style_def = styles[style_name]
            
            # 폰트
            if style_def.get("font"):
                print(f"[DEBUG] 제목 폰트 적용: paragraph[{idx}] -> {style_def['font']} (kind={kind}, style_name={style_name})")
                ops.append(EditOp(
                    target=f"paragraph[{idx}]",
                    action="set_font",
                    value=style_def["font"],
                    rationale=f"rules.styles.{style_name}.font",
                ))
            
            # 크기
            if style_def.get("size"):
                ops.append(EditOp(
                    target=f"paragraph[{idx}]",
                    action="set_font_size",
                    value=style_def["size"],
                    rationale=f"rules.styles.{style_name}.size",
                ))
            
            # 굵기
            if style_def.get("bold") is not None:
                ops.append(EditOp(
                    target=f"paragraph[{idx}]",
                    action="set_bold",
                    value=style_def["bold"],
                    rationale=f"rules.styles.{style_name}.bold",
                ))
            
            # 정렬
            if style_def.get("align"):
                ops.append(EditOp(
                    target=f"paragraph[{idx}]",
                    action="set_alignment",
                    value=style_def["align"],
                    rationale=f"rules.styles.{style_name}.align",
                ))
            
            # 들여쓰기 (kind 기준으로 결정, 공백 개수 무관)
            indent_level = None
            if kind == "bullet_item":
                indent_level = 1
            elif kind == "bullet_subitem":
                indent_level = 2
            elif kind == "step_title":
                indent_level = 1  # 조리 방법 하위 단계는 약간 들여쓰기
            elif kind == "subsection_title":
                indent_level = 1
            elif kind == "heading3" or kind == "section_marker":
                indent_level = 2
            else:
                # styles에 명시적으로 indent_level이 있으면 사용
                indent_level = style_def.get("indent_level", 0)
            
            if indent_level is not None and indent_level > 0:
                # indent_level * 2타 = indent_level * 7.2mm
                indent_mm = indent_level * 7.2
                ops.append(EditOp(
                    target=f"paragraph[{idx}]",
                    action="set_indent",
                    value={"left_mm": indent_mm},
                    rationale=f"kind={kind} based indent_level ({indent_level})",
                ))
        
        # 날짜 형식 정규화 (header_date, header_department인 경우)
        if kind in ("header_date", "header_department"):
            if date_format:
                ops.append(EditOp(
                    target=f"paragraph[{idx}]",
                    action="normalize_date",
                    value=date_format,
                    rationale="rules.patterns.date.canonical",
                ))
        
        # body, list_item도 이미 paragraph[*]에 본문 스타일 적용됨
        # 추가 스타일 적용 불필요
    
    # 6) 문단 간격 및 들여쓰기 적용 (layout_settings 기반)
    para_spacing = layout_settings.get("paragraph_spacing", {})
    indent_cfg = layout_settings.get("indent", {})
    table_spacing = layout_settings.get("table_spacing", {})
    
    # 변환 헬퍼 함수
    def lines_to_points(lines: float, base_line_pt: float = None) -> int:
        """줄 수를 포인트로 변환"""
        if base_line_pt is None:
            # 기본 줄간격: body 폰트 크기 × 줄간격 비율
            body_size = body.get("size_pt", 11)
            line_percent = line.get("percentage", 160)
            base_line_pt = body_size * (line_percent / 100.0)
        return int(round(lines * base_line_pt))
    
    def chars_to_cm(chars: int, char_width_mm: float = 3.6) -> float:
        """글자 수를 센티미터로 변환 (1타 = 3.6mm 기준)"""
        return (chars * char_width_mm) / 10.0
    
    # 문단 간격 설정
    body_spacing = para_spacing.get("body", {})
    section_spacing = para_spacing.get("section_title", {})
    subsec_spacing = para_spacing.get("subsection_title", {})
    
    for sec in sections:
        idx = sec.get("index", 0)
        kind = sec.get("kind", "body")
        level = sec.get("level", 1)
        
        # 섹션 제목 간격
        if kind == "section_title" and section_spacing:
            before = section_spacing.get("before_lines", 0)
            after = section_spacing.get("after_lines", 0)
            if before > 0 or after > 0:
                ops.append(EditOp(
                    target=f"paragraph[{idx}]",
                    action="set_paragraph_spacing",
                    value={
                        "space_before": lines_to_points(before),
                        "space_after": lines_to_points(after),
                    },
                    rationale="rules.layout_settings.paragraph_spacing.section_title"
                ))
        
        # 소제목 간격
        elif kind == "subsection_title" and subsec_spacing:
            before = subsec_spacing.get("before_lines", 0)
            after = subsec_spacing.get("after_lines", 0)
            if before > 0 or after > 0:
                ops.append(EditOp(
                    target=f"paragraph[{idx}]",
                    action="set_paragraph_spacing",
                    value={
                        "space_before": lines_to_points(before),
                        "space_after": lines_to_points(after),
                    },
                    rationale="rules.layout_settings.paragraph_spacing.subsection_title"
                ))
        
        # 본문 간격
        elif kind in ("body", "bullet_item", "labeled") and body_spacing:
            before = body_spacing.get("before_lines", 0)
            after = body_spacing.get("after_lines", 0)
            if before > 0 or after > 0:
                ops.append(EditOp(
                    target=f"paragraph[{idx}]",
                    action="set_paragraph_spacing",
                    value={
                        "space_before": lines_to_points(before),
                        "space_after": lines_to_points(after),
                    },
                    rationale="rules.layout_settings.paragraph_spacing.body"
                ))
        
        # 첫 줄 들여쓰기 (본문 계열만)
        if kind in ("body", "bullet_item", "labeled") and indent_cfg:
            base_chars = indent_cfg.get("body_first_line_chars", 0)
            sub_add = indent_cfg.get("subsection_additional_chars", 0)
            
            # 레벨에 따른 추가 들여쓰기 계산
            total_chars = base_chars
            if level > 1 and sub_add > 0:
                total_chars += sub_add * (level - 1)
            
            if total_chars > 0:
                ops.append(EditOp(
                    target=f"paragraph[{idx}]",
                    action="set_first_line_indent",
                    value={"cm": chars_to_cm(total_chars)},
                    rationale="rules.layout_settings.indent"
                ))
    
    # 표 위·아래 공백 처리
    if table_spacing:
        before_lines = table_spacing.get("before_lines", 0)
        after_lines = table_spacing.get("after_lines", 0)
        
        for i, sec in enumerate(sections):
            if sec.get("kind") == "table":
                idx = sec.get("index", 0)
                
                # 표 앞 문단에 after 간격 추가
                if before_lines > 0 and idx > 0:
                    # 이전 문단 찾기
                    prev_idx = None
                    for j in range(i - 1, -1, -1):
                        if sections[j].get("kind") != "table":
                            prev_idx = sections[j].get("index")
                            break
                    
                    if prev_idx is not None:
                        ops.append(EditOp(
                            target=f"paragraph[{prev_idx}]",
                            action="set_paragraph_spacing",
                            value={"space_after": lines_to_points(before_lines)},
                            rationale="rules.layout_settings.table_spacing.before"
                        ))
                
                # 표 뒤 문단에 before 간격 추가
                if after_lines > 0 and i + 1 < len(sections):
                    # 다음 문단 찾기
                    next_idx = None
                    for j in range(i + 1, len(sections)):
                        if sections[j].get("kind") != "table":
                            next_idx = sections[j].get("index")
                            break
                    
                    if next_idx is not None:
                        ops.append(EditOp(
                            target=f"paragraph[{next_idx}]",
                            action="set_paragraph_spacing",
                            value={"space_before": lines_to_points(after_lines)},
                            rationale="rules.layout_settings.table_spacing.after"
                        ))
    
    return ops

# ──────────────────────────────────────────────────────────────────────────────
# 6-1) 구조화 dict → AST 변환
# ──────────────────────────────────────────────────────────────────────────────
def format_section_label(sec_id: str, sec_index_within_parent: int, rules: dict) -> str:
    """
    섹션 ID를 공문서 규칙에 맞는 라벨로 변환
    
    Args:
        sec_id: 섹션 ID (예: "3", "3.1", "3.2") - 내부 구조 파악용
        sec_index_within_parent: 부모 섹션 내에서의 인덱스 (0부터 시작)
        rules: 규칙 dict
    
    Returns:
        변환된 라벨 (예: "3.", "가.", "나.")
        ⚠️ sec_id는 내부 구조 파악용이며, 실제 출력은 항상 numbering.levels에서 가져온 marker만 사용
    """
    # numbering.levels에서 규칙 가져오기
    numbering_levels = rules.get("numbering", {}).get("levels", ["1.", "가.", "1)", "가)", "⑴", "㈎"])
    
    # level 계산: sec_id의 점 개수로 레벨 판단
    level = sec_id.count(".") + 1  # "3" → 1, "3.1" → 2, "3.1.1" → 3
    
    # level에 맞는 numbering.levels의 marker 사용
    if level <= len(numbering_levels):
        level_marker = numbering_levels[level - 1]  # 인덱스는 0부터 시작
        
        # level 1: 숫자 유지 (sec_id의 숫자 부분 사용)
        if level == 1:
            # sec_id에서 숫자만 추출 (예: "3" → "3.")
            num_match = re.match(r"^(\d+)", sec_id)
            if num_match:
                return f"{num_match.group(1)}."
            # 폴백: level_marker 사용
            return level_marker
        
        # level 2 이상: numbering.levels의 패턴 사용
        # level_marker가 "가." 형식이면 인덱스에 맞는 한글 문자로 변환
        if "." in level_marker:
            base_char = level_marker.replace(".", "").replace(")", "")
            hangul_labels = ["가", "나", "다", "라", "마", "바", "사", "아", "자", "차", "카", "타", "파", "하"]
            if base_char in hangul_labels and sec_index_within_parent < len(hangul_labels):
                return f"{hangul_labels[sec_index_within_parent]}."
            # 인덱스가 범위를 벗어나면 level_marker 그대로 사용
            return level_marker
        elif ")" in level_marker:
            base_char = level_marker.replace(")", "").replace(".", "")
            hangul_labels = ["가", "나", "다", "라", "마", "바", "사", "아", "자", "차", "카", "타", "파", "하"]
            if base_char in hangul_labels and sec_index_within_parent < len(hangul_labels):
                return f"{hangul_labels[sec_index_within_parent]})"
            return level_marker
        else:
            # 기타 형식은 그대로 사용
            return level_marker
    
    # 폴백: numbering.levels가 없거나 레벨이 범위를 벗어나면
    # sec_id를 그대로 사용하지 않고, 최소한 level 1 형식으로 반환
    if "." not in sec_id:
        num_match = re.match(r"^(\d+)", sec_id)
        if num_match:
            return f"{num_match.group(1)}."
    # 하위 레벨은 기본 한글 형식 사용
    hangul_labels = ["가", "나", "다", "라", "마", "바", "사", "아", "자", "차", "카", "타", "파", "하"]
    if sec_index_within_parent < len(hangul_labels):
        return f"{hangul_labels[sec_index_within_parent]}."
    return "가."  # 최종 폴백


def convert_structured_to_ast(struct: dict, rules: dict = None) -> dict:
    """
    구조화된 dict를 AST 형식으로 변환
    
    Args:
        struct: {
            "title": "...",
            "summary": "...",
            "sections": [
                {
                    "id": "1",
                    "title": "...",
                    "type": "overview",
                    "meta": {...},
                    "blocks": [...]
                },
                ...
            ]
        }
    
    Returns:
        {"sections": [...]} 형식의 AST (to_ast_from_text()와 호환)
    """
    ast = []
    index = 0
    
    # title
    if struct.get("title"):
        ast.append({
            "type": "paragraph",
            "kind": "title",
            "text": struct["title"],
            "index": index,
            "locked": True,
            "needs_classification": False
        })
        index += 1
    
    # summary
    if struct.get("summary"):
        ast.append({
            "type": "paragraph",
            "kind": "summary",
            "text": struct["summary"],
            "index": index,
            "locked": True,
            "needs_classification": False
        })
        index += 1
    
    # sections
    # 부모 섹션별로 하위 섹션 인덱스 추적
    parent_sections = {}  # {parent_id: [child_secs]}
    for sec in struct.get("sections", []):
        sec_id = sec["id"]
        if "." not in sec_id:
            # 최상위 섹션
            parent_sections[sec_id] = []
        else:
            # 하위 섹션
            parent_id = sec_id.rsplit(".", 1)[0]
            if parent_id not in parent_sections:
                parent_sections[parent_id] = []
            parent_sections[parent_id].append(sec)
    
    for sec in struct.get("sections", []):
        # 섹션 헤더
        sec_id = sec["id"]
        # GPT가 준 level 우선, 없으면 sec_id 기반 계산
        sec_level = sec.get("level")
        if not isinstance(sec_level, int) or sec_level < 1 or sec_level > 4:
            sec_level = sec_id.count(".") + 1
        level = sec_level
        kind = "section_title" if level == 1 else "subsection_title"
        
        # 라벨 변환 (sec_id는 내부 구조 파악용, 실제 출력은 numbering.levels에서 가져온 marker만 사용)
        parent_id = sec_id.rsplit(".", 1)[0] if "." in sec_id else None
        child_index = 0
        if parent_id and parent_id in parent_sections:
            # 같은 부모의 하위 섹션들 중에서 현재 섹션의 인덱스 찾기
            for i, child_sec in enumerate(parent_sections[parent_id]):
                if child_sec["id"] == sec_id:
                    child_index = i
                    break
        
        label = format_section_label(sec_id, child_index, rules or {})
        
        # sec['title']에서 원본 번호 패턴 제거 (중복 방지)
        # 예: "3.1 현황 분석" → "현황 분석", "가. 현황 분석" → "현황 분석", "1 현황 분석" → "현황 분석"
        title_cleaned = sec['title']
        # 원본 번호 패턴 제거 (숫자.숫자, 숫자., 단일 숫자+공백, 가., 나. 등)
        title_cleaned = re.sub(r'^\s*\d+(?:\.\d+)*[\.\)]?\s+', '', title_cleaned)  # "3.1 ", "1 " 모두 제거
        title_cleaned = re.sub(r'^\s*[가-힣][\.\)]\s*', '', title_cleaned)  # "가. " 제거
        title_cleaned = title_cleaned.strip()
        
        ast.append({
            "type": "paragraph",
            "kind": kind,
            "text": f"{label} {title_cleaned}",
            "index": index,
            "level": level,
            "locked": True,
            "needs_classification": False
        })
        index += 1
        
        # meta (overview만)
        if sec.get("type") == "overview" and sec.get("meta"):
            # 규칙에서 날짜 형식 가져오기
            date_format = None
            if rules and isinstance(rules, dict):
                patterns = rules.get("patterns", {})
                date_pattern = patterns.get("date", {})
                date_format = date_pattern.get("canonical")
            
            for k, v in sec["meta"].items():
                # 작성일자 자동 교체
                if k in ("작성일자", "작성 일자") and v:
                    from checker.date_updater import get_today_string
                    v = get_today_string(date_format)
                
                ast.append({
                    "type": "paragraph",
                    "kind": "meta_key_value",
                    "key": k,
                    "value": v,
                    "text": f"{k}: {v}",  # 렌더링용
                    "level": sec_level,  # section level 상속
                    "index": index,
                    "locked": True,
                    "needs_classification": False
                })
                index += 1
        
        # blocks
        for blk in sec.get("blocks", []):
            # block의 level: paragraph에 명시된 level 우선, 없으면 section level 상속
            block_level = blk.get("level")
            if not isinstance(block_level, int) or block_level < 1 or block_level > 4:
                block_level = sec_level
            
            if blk["type"] == "paragraph":
                text = blk.get("text", "").strip()
                
                # 1) 한글 소제목 (가. / 나. / 다. …) 감지
                m = KOREAN_SUBSECTION_RX.match(text)
                if m:
                    ast.append({
                        "type": "paragraph",
                        "kind": "subsection_title",   # ★ 소제목으로 승격
                        "text": text,                 # "가. 현황 분석" 전체
                        "level": 2,
                        "index": index,
                        "locked": True,
                        "needs_classification": False,
                    })
                    index += 1
                    continue  # 이 블록은 더이상 body로 처리하지 않고 건너뜀
                
                # 2) 그 밖의 일반 paragraph는 기존처럼 body로
                ast.append({
                    "type": "paragraph",
                    "kind": "body",
                    "text": blk["text"],
                    "level": block_level,  # section level 상속
                    "index": index,
                    "locked": True,
                    "needs_classification": False
                })
                index += 1
            elif blk["type"] == "bullet":
                # bullet_item은 parent보다 한 단계 더 들여쓰기 (선택적)
                bullet_level = block_level
                if blk.get("treat_as_sublevel", False):
                    bullet_level = min(block_level + 1, 4)  # 최대 level 4
                ast.append({
                    "type": "paragraph",
                    "kind": "bullet_item",
                    "text": blk["text"],
                    "level": bullet_level,  # section level 상속 (또는 +1)
                    "index": index,
                    "locked": True,
                    "needs_classification": False
                })
                index += 1
            elif blk["type"] == "table":
                ast.append({
                    "type": "table",
                    "kind": "table",
                    "header": blk["data"].get("header", []),
                    "rows": blk["data"].get("rows", []),
                    "index": index,
                    "locked": True,
                    "needs_classification": False
                })
                index += 1
            elif blk["type"] == "labeled":
                label = blk.get("label", "")
                text = blk.get("text", "")
                # 디버깅: 6번 결론 관련 labeled 블록 로깅
                if "핵심 요약" in label or "향후 추진 방향" in label or "요청 사항" in label:
                    print(f"[DEBUG convert_structured_to_ast] labeled 블록 감지: label={label}, text={text[:50]}..., role={blk.get('role', '')}")
                ast.append({
                    "type": "paragraph",
                    "kind": "labeled",   # ★ 헤딩 아님
                    "label": label,
                    "text": text,
                    "role": blk.get("role"),  # "summary", "direction", "request" 등
                    "level": block_level,  # section level 상속
                    "index": index,
                    "locked": True,
                    "needs_classification": False
                })
                index += 1
            elif blk["type"] == "unknown":
                # 구조화 파서가 인식 못한 줄
                ast.append({
                    "type": "paragraph",
                    "kind": "body",  # 임시
                    "text": blk["text"],
                    "level": block_level,  # section level 상속
                    "index": index,
                    "locked": False,
                    "needs_classification": True  # GPT 분류 필요
                })
                index += 1
    
    return {"sections": ast}

# ──────────────────────────────────────────────────────────────────────────────
# 7) 메인: Edit Plan 생성 (순수 규칙 기반)
# ──────────────────────────────────────────────────────────────────────────────
def make_edit_plan(
    text_or_ast: str | dict,
    rules: dict,
    meta: dict | None = None,
    llm_complete: T.Callable[[str, str], str] | None = None,
) -> dict:
    """
    입력: 원문 텍스트 또는 AST, 규칙(rules.json), 메타(doc_type/company 등)
    출력: plan(dict)  # {"plan_version":"1.0","ops":[...],"constraints":{...}}
    
    GPT 기반 Sentence Classifier 방식:
    - 모든 줄을 GPT로 분류 (title, receiver, sender, heading1, heading2, bullet1, bullet2, body, attachment, closing)
    - GPT 출력을 그대로 AST로 사용
    - GPT 실패 시 규칙 기반 fallback 사용
    
    현재 적용 범위:
    - 본문 폰트/크기/줄간격 (typography.body) - 모든 문단에 기본 적용
    - 문서 여백 (margins)
    - 기본 문단 스타일 (Normal) - 모든 문단에 기본 적용
    - 제목 스타일 (heading_lv1) - Heading 1, 제목 폰트/크기
    - 소제목 스타일 (heading_lv2) - Heading 2, 소제목 폰트/크기
    - 메타 정보 (meta) - 본문 스타일 유지
    
    AST 기반 자동 분류:
    - heading_lv1: "1. 조사 개요" 같은 번호 패턴
    - heading_lv2: "□ 웹사이트" 또는 "조사 개요 :" 같은 패턴
    - meta: "2020. 12. 22. 미디어운영팀" 같은 날짜/헤더 정보
    - body: 일반 본문
    - list_item: "-", "1)", "가)" 등으로 시작하는 리스트
    
    비활성화된 기능:
    - 번호 목록 스타일 적용 (텍스트에 이미 번호가 있어서 Word 스타일과 중복 발생)
    """
    # LLM 함수가 없으면 기본 함수 사용
    if llm_complete is None:
        llm_complete = default_llm_complete if (os.getenv("GMS_URL") or os.getenv("OPENAI_API_KEY")) else None
    
    # AST 타입 체크 (dict 또는 list)
    if isinstance(text_or_ast, (dict, list)):
        # dict인 경우: {"sections": [...]} 형식
        if isinstance(text_or_ast, dict):
            ast = text_or_ast
        else:
            # list인 경우: [{"kind": "...", ...}, ...] 형식
            ast = {"sections": text_or_ast}
        
        # needs_classification 노드만 GPT에 넘기기 (2차 개선 시 구현)
        # uncertain_nodes = [
        #     n for n in ast.get("sections", [])
        #     if n.get("needs_classification", False) and not n.get("locked", False)
        # ]
        # if uncertain_nodes and llm_complete:
        #     try:
        #         gpt_results = classify_uncertain_nodes(uncertain_nodes, llm_complete)
        #         ast = update_ast_with_gpt_results(ast, gpt_results)
        #     except Exception as e:
        #         print(f"[WARN] GPT 분류 실패: {e}, 기존 kind 유지")
    else:
        # 기존 텍스트 경로
        ast = to_ast_from_text(text_or_ast, llm_complete=llm_complete)
    
    spec = build_target_spec(rules, meta or {})
    
    # ✅ LLM 없이 순수 규칙 기반으로만 ops 생성
    ops = _plan_with_rules(ast, spec, rules)
    
    # target 정규화 (혹시라도 "heading" 등이 남아 있으면)
    for op in ops:
        tgt = op.target or ""
        tgt = tgt.replace("body.paragraph", "paragraph").replace("heading", "paragraph")
        if not tgt.startswith("paragraph") and tgt != "document":
            tgt = "paragraph[*]"
        op.target = tgt
    
    # EditPlan 감싸기
        plan = EditPlan(
        plan_version="1.0",
                ops=ops,
        constraints={"idempotent": True, "allowed_actions": ALLOWED_ACTIONS},
    )
    plan_dict = plan.to_dict()
    
    # plan에 AST 포함
    plan_dict["ast"] = ast
    
    # plan에 rules 포함 (formatter에서 사용)
    plan_dict["rules"] = rules
    
    # 요약 로그
    action_counts = {}
    for op in ops:
        action_counts[op.action] = action_counts.get(op.action, 0) + 1
    summary = ", ".join(f"{k}={v}" for k, v in sorted(action_counts.items()))
    print(f"[Planner] rules_only ops={len(ops)} ({summary})")
    
    return plan_dict
