"""규칙 데이터 구조 정의"""
from dataclasses import dataclass, asdict
from typing import List, Dict, Any, Optional


@dataclass
class FontRule:
    """폰트 규칙"""
    name: str  # 폰트 이름
    size: int  # 크기
    bold: bool = False
    italic: bool = False
    underline: bool = False
    
    
@dataclass
class SpacingRule:
    """띄어쓰기 규칙"""
    word_spacing: float = 1.0
    character_spacing: float = 0.0
    line_spacing: float = 160.0  # 퍼센트


@dataclass
class IndentationRule:
    """들여쓰기 규칙"""
    first_line_indent: int = 0  # 첫 줄 들여쓰기
    left_indent: int = 0  # 왼쪽 들여쓰기
    right_indent: int = 0  # 오른쪽 들여쓰기


@dataclass
class DateFormatRule:
    """날짜 형식 규칙"""
    format: str = ""  # 예: YYYY-MM-DD, MM/DD/YYYY 등
    patterns: List[str] = None  # 추출된 날짜 패턴들
    
    def __post_init__(self):
        if self.patterns is None:
            self.patterns = []


@dataclass
class PunctuationRule:
    """문장부호 규칙"""
    comma: str = ","  # 쉼표
    period: str = "."  # 마침표
    question: str = "?"  # 물음표
    exclamation: str = "!"  # 느낌표


@dataclass
class LayoutRule:
    """문서 레이아웃 규칙"""
    page_size: str = "A4"  # 용지 크기
    margin_top: int = 20  # 상 여백 (mm)
    margin_bottom: int = 20  # 하 여백 (mm)
    margin_left: int = 20  # 좌 여백 (mm)
    margin_right: int = 20  # 우 여백 (mm)
    paragraph_spacing_before: int = 0  # 문단 앞 간격 (pt)
    paragraph_spacing_after: int = 6  # 문단 뒤 간격 (pt)
    line_spacing: float = 160.0  # 줄간격 (%)


@dataclass
class HeadingStyle:
    """제목 스타일"""
    font_size: int
    bold: bool = True
    align: str = "left"  # left, center, right
    page_break: bool = False


@dataclass
class StyleRule:
    """제목·본문 스타일 규칙"""
    heading1: HeadingStyle = None  # 16pt/볼드/가운데
    heading2: HeadingStyle = None  # 13pt/볼드/왼쪽
    heading3: HeadingStyle = None  # 11pt/볼드/왼쪽
    body_text: FontRule = None  # 본문 스타일
    heading_number_style: str = "dot"  # 번호 스타일: dot (1.1) 또는 paren (1) 1)
    
    def __post_init__(self):
        if self.heading1 is None:
            self.heading1 = HeadingStyle(16, True, "center")
        if self.heading2 is None:
            self.heading2 = HeadingStyle(13, True, "left")
        if self.heading3 is None:
            self.heading3 = HeadingStyle(11, True, "left")


@dataclass
class NumberFormatRule:
    """숫자·단위·날짜·시간 포맷 규칙"""
    thousand_separator: str = ","  # 천 단위 구분
    decimal_places: int = 2  # 소수 자릿수
    percent_format: str = "%"  # 퍼센트 (공백 없이)
    currency_format: str = "₩ "  # 통화 (통화기호+공백)
    time_format: str = "24h"  # 시간 (24시간제)
    range_dash: str = "–"  # 범위 표기 (en dash)
    
    # 추출된 패턴들
    number_patterns: List[str] = None
    time_patterns: List[str] = None
    currency_patterns: List[str] = None
    
    def __post_init__(self):
        if self.number_patterns is None:
            self.number_patterns = []
        if self.time_patterns is None:
            self.time_patterns = []
        if self.currency_patterns is None:
            self.currency_patterns = []


@dataclass
class ReplacementRule:
    """금칙/치환 규칙 (자동 수정)"""
    replacements: List[Dict[str, str]] = None  # 찾을 패턴 -> 바꿀 패턴
    forbidden_words: List[str] = None  # 금칙어 목록
    recommended_words: List[str] = None  # 권장어 목록 (forbidden_words와 매칭)
    
    def __post_init__(self):
        if self.replacements is None:
            # 기본 치환 규칙
            self.replacements = [
                {"pattern": r'\s{2,}', "replacement": " "},  # 다중 공백 1칸으로
                {"pattern": r'\.{2,}', "replacement": "."},  # 연속 마침표
                {"pattern": r'!+', "replacement": "!"},  # 연속 느낌표
                # 한글+영문/숫자 사이 공백
                {"pattern": r'([가-힣])([A-Za-z0-9])', "replacement": r'\1 \2'},
                {"pattern": r'([A-Za-z0-9])([가-힣])', "replacement": r'\1 \2'},
            ]
        if self.forbidden_words is None:
            self.forbidden_words = ["최대한", "기여드리다", "의의"]
        if self.recommended_words is None:
            self.recommended_words = ["가능한", "기여하다", "의"]


@dataclass
class TemplateElementRule:
    """템플릿 요소 규칙 (고정 레이아웃 요소)"""
    id: str
    type: str  # text, line, box, table, logo, image
    page: int
    bbox_pct: Dict[str, float]  # x_pct, y_pct, width_pct, height_pct
    text: Optional[str] = None
    text_norm: Optional[str] = None
    font: Optional[Dict[str, Any]] = None
    style: Optional[Dict[str, Any]] = None
    fingerprint: Optional[str] = None


@dataclass
class DocumentRules:
    """문서 전체 규칙"""
    font: FontRule
    spacing: SpacingRule
    indentation: IndentationRule
    date_format: DateFormatRule
    punctuation: PunctuationRule
    layout: LayoutRule = None  # 새로 추가
    styles: StyleRule = None  # 새로 추가
    number_format: NumberFormatRule = None  # 새로 추가
    replacements: ReplacementRule = None  # 새로 추가
    # HWPX 확장 규칙
    fonts_by_style: Dict[str, Dict[str, Any]] = None  # 예: {"Heading1": {name,size,bold}}
    fonts_by_script: Dict[str, Dict[str, Any]] = None  # 예: {"KR": {name}, "LATIN": {name}}
    fonts_by_region: Dict[str, Dict[str, Any]] = None  # 예: {"Header": {...}, "Meta": {...}}
    images: Dict[str, Any] = None  # 헤더 로고/본문 이미지 배치 규칙 등
    template_elements: List[Dict[str, Any]] = None  # 템플릿 요소 (고정 레이아웃 요소)
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리로 변환"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DocumentRules':
        """딕셔너리에서 생성"""
        result = cls(
            font=FontRule(**data.get('font', {})),
            spacing=SpacingRule(**data.get('spacing', {})),
            indentation=IndentationRule(**data.get('indentation', {})),
            date_format=DateFormatRule(**data.get('date_format', {})),
            punctuation=PunctuationRule(**data.get('punctuation', {}))
        )
        # 새로운 규칙들 (있으면 추가)
        if 'layout' in data:
            result.layout = LayoutRule(**data.get('layout', {}))
        if 'styles' in data:
            styles_data = data.get('styles', {})
            if isinstance(styles_data, dict):
                # heading1, heading2, heading3이 딕셔너리인 경우 HeadingStyle 객체로 변환
                heading1 = HeadingStyle(**styles_data.get('heading1', {})) if isinstance(styles_data.get('heading1'), dict) else styles_data.get('heading1')
                heading2 = HeadingStyle(**styles_data.get('heading2', {})) if isinstance(styles_data.get('heading2'), dict) else styles_data.get('heading2')
                heading3 = HeadingStyle(**styles_data.get('heading3', {})) if isinstance(styles_data.get('heading3'), dict) else styles_data.get('heading3')
                body_text_data = styles_data.get('body_text')
                body_text = FontRule(**body_text_data) if isinstance(body_text_data, dict) else body_text_data
                result.styles = StyleRule(
                    heading1=heading1,
                    heading2=heading2,
                    heading3=heading3,
                    body_text=body_text,
                    heading_number_style=styles_data.get('heading_number_style', 'dot')
                )
            else:
                result.styles = styles_data
        if 'number_format' in data:
            result.number_format = NumberFormatRule(**data.get('number_format', {}))
        if 'replacements' in data:
            result.replacements = ReplacementRule(**data.get('replacements', {}))
        # 확장 규칙 로드 (있을 때만 적용)
        if 'fonts_by_style' in data:
            result.fonts_by_style = data.get('fonts_by_style')
        if 'fonts_by_script' in data:
            result.fonts_by_script = data.get('fonts_by_script')
        if 'fonts_by_region' in data:
            result.fonts_by_region = data.get('fonts_by_region')
        if 'images' in data:
            result.images = data.get('images')
        if 'template_elements' in data:
            result.template_elements = data.get('template_elements')
        return result
