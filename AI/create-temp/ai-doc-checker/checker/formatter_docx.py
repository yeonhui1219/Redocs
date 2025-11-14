# -*- coding: utf-8 -*-
from io import BytesIO
from typing import Dict, Any
import re
from docx import Document
from docx.shared import Pt, Mm, RGBColor
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.oxml.ns import qn

# ──────────────────────────────────────────────────────────────────────────────
# 1) 정규화 상수 및 정규화 함수
# ──────────────────────────────────────────────────────────────────────────────

# 폰트 크기 정규화 상수
MIN_FONT_PT = 5
MAX_FONT_PT = 40
DEFAULT_FONT_PT = 11.0

# 줄 간격 정규화 상수
MIN_LINE_PERCENT = 80
MAX_LINE_PERCENT = 300
DEFAULT_LINE_PERCENT = 160.0

# 여백(mm) 정규화 상수
MIN_MARGIN_MM = 5
MAX_MARGIN_MM = 50
DEFAULT_MARGINS_MM = {
    "top_mm": 20.0,
    "bottom_mm": 15.0,
    "left_mm": 25.0,
    "right_mm": 25.0,
}

def _normalize_font_size(raw):
    """
    rules/plan에서 온 raw 값을 안전한 pt(float) 값으로 변환.
    - dict, str, int, float 등 다 받되
    - 이상한 값이면 DEFAULT_FONT_PT로 폴백
    """
    # 1) dict인 경우 (예: {"body": 11, "title": 14})
    if isinstance(raw, dict):
        # 우선 body → title → 첫 값 순으로 시도
        for key in ("body", "title"):
            if key in raw:
                raw = raw[key]
                break
        else:
            # 아무 키도 없으면 임의로 첫 번째 값 사용
            try:
                raw = next(iter(raw.values()))
            except StopIteration:
                return DEFAULT_FONT_PT
    
    # 2) 숫자인 경우 바로 float로
    if isinstance(raw, (int, float)):
        size = float(raw)
    # 3) 문자열인 경우: "11pt", "본문 11포인트" 등에서 숫자만 뽑기
    elif isinstance(raw, str):
        m = re.search(r'(\d+(\.\d+)?)', raw)
        if not m:
            # 숫자 자체가 없으면 디폴트
            return DEFAULT_FONT_PT
        size = float(m.group(1))
    else:
        # 알 수 없는 타입이면 디폴트
        return DEFAULT_FONT_PT
    
    # 4) 말도 안 되는 숫자 방어 (예: 0, 1000, 음수 등)
    if not (MIN_FONT_PT <= size <= MAX_FONT_PT):
        # 여기서 한 번 디버그 찍어봐도 좋음
        print(f"[WARN] abnormal font size {size} from raw={raw!r}, fallback to default")
        return DEFAULT_FONT_PT
    
    return size

def _normalize_line_spacing(raw):
    """
    rules/plan에서 온 줄간격 값을 안전한 퍼센트(float)로 변환.
    - 160, "160", "160%", {"body": 160} 다 처리
    - 1.6 처럼 들어오면 160으로 간주
    """
    # dict인 경우 (예: {"body": 160, "title": 180})
    if isinstance(raw, dict):
        for key in ("body", "title"):
            if key in raw:
                raw = raw[key]
                break
        else:
            try:
                raw = next(iter(raw.values()))
            except StopIteration:
                return DEFAULT_LINE_PERCENT
    
    # 숫자형이면 바로
    if isinstance(raw, (int, float)):
        val = float(raw)
    # 문자열이면 숫자 부분만 추출 ("160%", "줄간격 160" 등)
    elif isinstance(raw, str):
        m = re.search(r'(\d+(\.\d+)?)', raw)
        if not m:
            return DEFAULT_LINE_PERCENT
        val = float(m.group(1))
    else:
        return DEFAULT_LINE_PERCENT
    
    # 1.6 처럼 "배수"로 들어왔을 가능성 → 10 이하이면 *100
    if 0 < val <= 10:
        val = val * 100.0
    
    # 범위 방어
    if not (MIN_LINE_PERCENT <= val <= MAX_LINE_PERCENT):
        return DEFAULT_LINE_PERCENT
    
    return val

def _normalize_margin_value(raw, fallback: float) -> float:
    """
    rules/plan에서 온 여백 값을 안전한 mm(float)로 변환.
    - "20", "20mm", "위쪽 20mm" 같은 것도 처리
    - 범위를 벗어나면 fallback 사용
    """
    # 숫자형이면 그대로
    if isinstance(raw, (int, float)):
        val = float(raw)
    elif isinstance(raw, str):
        m = re.search(r'(\d+(\.\d+)?)', raw)
        if not m:
            return fallback
        val = float(m.group(1))
    else:
        return fallback
    
    if not (MIN_MARGIN_MM <= val <= MAX_MARGIN_MM):
        print(f"[WARN] abnormal margin {val} from raw={raw!r}, fallback={fallback}")
        return fallback
    
    return val

def _normalize_margins(raw: dict) -> dict:
    """
    {"top_mm": ..., "bottom_mm": ..., ...} dict를 안전한 float mm dict로 변환.
    """
    base = DEFAULT_MARGINS_MM
    if not isinstance(raw, dict):
        return base.copy()
    
    top = _normalize_margin_value(raw.get("top_mm") or raw.get("top"), base["top_mm"])
    bottom = _normalize_margin_value(raw.get("bottom_mm") or raw.get("bottom"), base["bottom_mm"])
    left = _normalize_margin_value(raw.get("left_mm") or raw.get("left"), base["left_mm"])
    right = _normalize_margin_value(raw.get("right_mm") or raw.get("right"), base["right_mm"])
    
    return {
        "top_mm": top,
        "bottom_mm": bottom,
        "left_mm": left,
        "right_mm": right,
    }

# ──────────────────────────────────────────────────────────────────────────────
# 2) Plan 적용 메인 함수
# ──────────────────────────────────────────────────────────────────────────────

def apply_plan_to_docx(input_docx: bytes, plan: Dict[str, Any]) -> bytes:
    doc = Document(BytesIO(input_docx))
    applied = 0
    skipped = []
    action_counts = {}  # action별 적용/스킵 카운트
    
    for op in plan.get("ops", []):
        before = applied
        action = op.get("action")
        target = op.get("target", "")
        value = op.get("value")
        
        # action별 카운트 초기화
        if action not in action_counts:
            action_counts[action] = {"applied": 0, "skipped": 0}
        
        skip_reason = None
        
        if action == "set_font":
            if not value:
                skip_reason = "value is empty"
            else:
                if target.startswith("heading["):
                    _set_font_heading(doc, target, value)
                else:
                    _set_font(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "set_font_size":
            if not value:
                skip_reason = "value is empty"
            else:
                if target.startswith("heading["):
                    _set_font_size_heading(doc, target, value)
                else:
                    _set_font_size(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "set_line_spacing":
            if not value:
                skip_reason = "value is empty"
            else:
                _set_line_spacing(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "promote_heading":
            if not value or not isinstance(value, dict):
                skip_reason = "value is not dict or empty"
            else:
                _promote_heading(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "apply_numbering":
            if not value or not isinstance(value, dict):
                skip_reason = "value is not dict or empty"
            else:
                _apply_numbering(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "normalize_spacing":
            _normalize_spacing(doc, target)
            applied += 1
            action_counts[action]["applied"] += 1
        elif action == "normalize_punctuation":
            _normalize_punctuation(doc, target)
            applied += 1
            action_counts[action]["applied"] += 1
        elif action == "normalize_date":
            if not value:
                skip_reason = "value (format_str) is empty"
            else:
                _normalize_date(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "set_paragraph_style":
            if not value:
                skip_reason = "value (style_name) is empty"
            else:
                _set_paragraph_style(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "set_font_color":
            if not value:
                skip_reason = "value (color) is empty"
            else:
                _set_font_color(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "set_bold":
            if value is None:
                skip_reason = "value (bold) is None"
            else:
                _set_bold(doc, target, bool(value))
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "set_alignment":
            if not value:
                skip_reason = "value (alignment) is empty"
            else:
                _set_alignment(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "set_indent":
            if not value or not isinstance(value, dict):
                skip_reason = "value is not dict or empty"
            else:
                _set_indent(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "set_margins":
            # set_margins는 target 무시 (문서 레벨)
            if not value or not isinstance(value, dict):
                skip_reason = "value is not dict or empty"
            else:
                _set_margins(doc, value)
                applied += 1
                action_counts[action]["applied"] += 1
        else:
            skip_reason = f"unknown action: {action}"
        
        if applied == before:
            # 스킵된 경우
            skipped.append({
                "action": action,
                "target": target,
                "value": str(value)[:50] if value else None,  # value 일부만 표시
                "reason": skip_reason or "action handler returned without applying"
            })
            action_counts[action]["skipped"] += 1
    
    # 상세 로그 출력
    print(f"[Formatter] applied={applied}, skipped={len(skipped)}")
    if action_counts:
        action_summary = ", ".join([f"{k}: applied={v['applied']}, skipped={v['skipped']}" for k, v in sorted(action_counts.items())])
        print(f"[Formatter] by action: {action_summary}")
    if skipped:
        print(f"[Formatter] skipped details (showing all {len(skipped)}):")
        for skip in skipped[:10]:  # 최대 10개까지 출력
            print(f"  - {skip['action']} on {skip['target']}: {skip['reason']} (value: {skip['value']})")
    
    bio = BytesIO()
    doc.save(bio)
    bio.seek(0)
    return bio.getvalue()

# ──────────────────────────────────────────────────────────────────────────────
# 3) Helper 함수 (문단 반복, 타겟 매칭)
# ──────────────────────────────────────────────────────────────────────────────

def _iter_paragraphs(doc):
    for i, p in enumerate(doc.paragraphs):
        yield i, p

def _match_target_paragraph(target: str, i: int) -> bool:
    if target == "paragraph[*]": return True
    if target.startswith("paragraph[") and target.endswith("]"):
        n = target[len("paragraph["):-1]
        return n.isdigit() and int(n) == i
    return False

def _match_target_heading(target: str, paragraph) -> bool:
    """Heading 스타일 문단 매칭"""
    if target == "heading[*]": 
        style_name = paragraph.style.name if paragraph.style else ""
        return style_name.startswith("Heading")
    return False

# ──────────────────────────────────────────────────────────────────────────────
# 4) 실제 적용 함수들 (폰트, 크기, 줄간격, 여백, 정렬, 볼드, 색상, 들여쓰기 등)
# ──────────────────────────────────────────────────────────────────────────────

def _set_font(doc, target: str, font_name: str):
    """폰트 설정 (eastAsia, ascii, hAnsi 속성 모두 포함)"""
    if not font_name: return
    
    # 폰트 이름 별칭 변환 (convert_txt_to_word.py 방식)
    alias = {"굴림체": "굴림", "돋움체": "돋움", "바탕체": "바탕"}
    font_name = alias.get(font_name, font_name)
    
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        for r in p.runs:
            r.font.name = font_name
            # 한글/영문/한자 폰트를 위해 eastAsia, ascii, hAnsi 속성 모두 설정
            try:
                rPr = r.element.rPr
                if rPr is None:
                    rPr = r.element._add_rPr()  # type: ignore
                rFonts = rPr.rFonts
                if rFonts is None:
                    rFonts = rPr._add_rFonts()  # type: ignore
                # convert_txt_to_word.py 방식: 3가지 속성 모두 설정
                for key in ("w:eastAsia", "w:ascii", "w:hAnsi"):
                    rFonts.set(qn(key), font_name)
            except:
                # 폰트 설정 실패 시 무시 (폰트 이름은 이미 설정됨)
                pass

def _set_font_size(doc, target: str, value):
    """
    폰트 크기 설정 (안전한 정규화 포함)
    """
    # 디버그: 이상한 값이 들어오는지 확인
    print(f"[DEBUG] font_size raw value: {repr(value)[:200]}, len: {len(str(value))}")
    
    # value → 안전한 pt 값으로 정규화
    size_pt = _normalize_font_size(value)
    
    # (선택) 디버깅용 로그
    # print(f"[FONT_SIZE] target={target!r}, raw={value!r}, size_pt={size_pt}")
    
    if not size_pt:
        return
    
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        for r in p.runs:
            r.font.size = Pt(size_pt)

def _set_font_heading(doc, target: str, font_name: str):
    """Heading 스타일 문단에만 폰트 적용 (eastAsia, ascii, hAnsi 속성 모두 포함)"""
    if not font_name: return
    
    # 폰트 이름 별칭 변환 (convert_txt_to_word.py 방식)
    alias = {"굴림체": "굴림", "돋움체": "돋움", "바탕체": "바탕"}
    font_name = alias.get(font_name, font_name)
    
    for i, p in _iter_paragraphs(doc):
        if not _match_target_heading(target, p): continue
        for r in p.runs:
            r.font.name = font_name
            # 한글/영문/한자 폰트를 위해 eastAsia, ascii, hAnsi 속성 모두 설정
            try:
                rPr = r.element.rPr
                if rPr is None:
                    rPr = r.element._add_rPr()  # type: ignore
                rFonts = rPr.rFonts
                if rFonts is None:
                    rFonts = rPr._add_rFonts()  # type: ignore
                # convert_txt_to_word.py 방식: 3가지 속성 모두 설정
                for key in ("w:eastAsia", "w:ascii", "w:hAnsi"):
                    rFonts.set(qn(key), font_name)
            except:
                pass

def _set_font_size_heading(doc, target: str, value):
    """Heading 스타일 문단에만 폰트 크기 적용 (안전한 정규화 포함)"""
    # 디버그: 이상한 값이 들어오는지 확인
    print(f"[DEBUG] font_size_heading raw value: {repr(value)[:200]}, len: {len(str(value))}")
    
    # value → 안전한 pt 값으로 정규화
    size_pt = _normalize_font_size(value)
    
    if not size_pt:
        return
    
    for i, p in _iter_paragraphs(doc):
        if not _match_target_heading(target, p): continue
        for r in p.runs:
            r.font.size = Pt(size_pt)

def _set_line_spacing(doc, target: str, percent):
    if percent is None or percent == "":
        return
    
    try:
        percent_val = _normalize_line_spacing(percent)
    except Exception as e:
        print(f"[LINE_SPACING][WARN] normalize failed: {e}, raw={repr(percent)[:200]}")
        percent_val = DEFAULT_LINE_PERCENT
    
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i):
            continue
        p.paragraph_format.line_spacing = percent_val / 100.0

def _promote_heading(doc, target: str, value: Dict[str, Any]):
    """정규식으로 제목 패턴 매칭 후 Heading 스타일 적용"""
    if not value: return
    regexes = value.get("regexes", [])
    level = value.get("level", 1)
    if not regexes or level < 1 or level > 9:
        return
    
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        text = p.text.strip()
        for regex in regexes:
            if re.match(regex, text):
                style_name = f"Heading {level}"
                try:
                    p.style = style_name
                    break
                except:
                    # 스타일이 없으면 생성 시도하지 않고 스킵
                    pass

def _apply_numbering(doc, target: str, value: Dict[str, Any]):
    """계층적 번호 매기기 적용 (하위 항목은 상위 대비 2타 들여쓰기) + bullet 처리"""
    if not value: return
    scheme = value.get("scheme", [])
    restart_per_heading = value.get("restart_per_heading", False)
    bullets = value.get("bullets", ["□", "○", "-", "•"])  # bullet 패턴 (기본값)
    if not scheme:
        return
    
    # scheme 평탄화 (리스트의 리스트인 경우 처리)
    flat_scheme = []
    for item in scheme:
        if isinstance(item, list):
            # 리스트인 경우 첫 번째 요소만 사용 (또는 평탄화)
            flat_scheme.extend([str(x) for x in item if isinstance(x, str)])
        elif isinstance(item, str):
            flat_scheme.append(item)
    if not flat_scheme:
        return
    
    scheme = flat_scheme  # 평탄화된 scheme 사용
    
    # 계층 추적 변수
    depth_counters = {}  # {depth: counter}
    base_indent_mm = 0  # 첫 번째 항목의 들여쓰기 기준점
    first_paragraph_found = False
    
    # 헤딩 레벨 추적 (restart_per_heading용)
    current_heading_level = None
    
    def calculate_depth_from_indent(paragraph, base_mm):
        """들여쓰기로 깊이 계산 (2타 = 7.2mm 단위)"""
        if not paragraph.paragraph_format.left_indent:
            return 0
        indent_mm = paragraph.paragraph_format.left_indent.mm
        depth = int((indent_mm - base_mm) / 7.2)  # 2타 단위
        return max(0, min(depth, len(scheme) - 1))  # 0 ~ scheme 길이-1 범위
    
    def detect_depth_from_pattern(text, scheme_list):
        """텍스트 시작 패턴으로 깊이 판단 (번호 패턴만)"""
        for depth, pattern in enumerate(scheme_list):
            if isinstance(pattern, str) and text.startswith(pattern):
                return depth
        return None  # 매칭 안 됨
    
    def detect_bullet_pattern(text, bullet_list):
        """bullet 패턴 감지 (□, ○, -, • 등)"""
        for bullet in bullet_list:
            if isinstance(bullet, str) and text.startswith(bullet):
                return bullet
        return None
    
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        
        # 헤딩 레벨 확인 (restart_per_heading용)
        style_name = p.style.name if p.style else ""
        if style_name.startswith("Heading"):
            try:
                new_heading_level = int(style_name.split()[-1])
                if restart_per_heading and new_heading_level != current_heading_level:
                    # 헤딩 레벨이 바뀌면 모든 카운터 리셋
                    depth_counters = {}
                current_heading_level = new_heading_level
            except:
                pass
        
        text = p.text.strip()
        if not text:
            continue
        
        # 0. bullet 패턴 처리 (번호보다 우선)
        bullet_pattern = detect_bullet_pattern(text, bullets)
        if bullet_pattern:
            # bullet 뒤 공백 정규화 (1타 공백 보장)
            remaining = text[len(bullet_pattern):]
            if remaining and not remaining.startswith(" "):
                # 공백이 없으면 추가
                body_text = remaining.strip()
                p.text = f"{bullet_pattern} {body_text}"
            else:
                # 공백이 있으면 그대로 유지 (띄어쓰기만 정규화)
                body_text = remaining.strip()
                p.text = f"{bullet_pattern} {body_text}" if body_text else bullet_pattern
            continue  # bullet 처리 후 다음 문단으로
        
        # 1. 패턴 매칭으로 깊이 판단
        pattern_depth = detect_depth_from_pattern(text, scheme)
        
        # 2. 들여쓰기로 깊이 판단
        if not first_paragraph_found and pattern_depth is not None:
            # 첫 번째 번호 항목의 들여쓰기를 기준점으로 설정
            if p.paragraph_format.left_indent:
                base_indent_mm = p.paragraph_format.left_indent.mm
            first_paragraph_found = True
        
        indent_depth = calculate_depth_from_indent(p, base_indent_mm)
        
        # 3. 깊이 결정 (들여쓰기 우선, 없으면 패턴 매칭)
        if pattern_depth is not None:
            depth = max(indent_depth, pattern_depth)  # 둘 중 큰 값 사용
        else:
            depth = indent_depth  # 패턴 매칭 안 되면 들여쓰기만 사용
        
        # 패턴 매칭이 안 되면 스킵
        if pattern_depth is None and depth == 0:
            continue
        
        # 4. 상위 레벨이 바뀌면 하위 카운터 리셋
        for d in list(depth_counters.keys()):
            if d > depth:
                del depth_counters[d]
        
        # 5. 현재 깊이의 패턴 사용
        if depth >= len(scheme):
            depth = len(scheme) - 1  # 범위 초과 방지
        
        pattern = scheme[depth]
        
        # 6. 카운터 증가
        depth_counters[depth] = depth_counters.get(depth, 0) + 1
        counter = depth_counters[depth]
        
        # 7. 실제 번호 생성 (카운터 반영)
        def make_number_from_pattern(pattern_sample: str, counter: int) -> str:
            """패턴 샘플과 카운터로 실제 번호 생성"""
            # 간단한 패턴 매칭
            if pattern_sample == "1.":
                return f"{counter}."
            elif pattern_sample == "1)":
                return f"{counter})"
            elif pattern_sample == "(1)":
                return f"({counter})"
            elif pattern_sample == "가.":
                # 한글 번호: 가, 나, 다, 라, 마, 바, 사, 아, 자, 차, 카, 타, 파, 하
                hangul_list = ["가", "나", "다", "라", "마", "바", "사", "아", "자", "차", "카", "타", "파", "하"]
                if 1 <= counter <= len(hangul_list):
                    return f"{hangul_list[counter-1]}."
                return f"{counter}."
            elif pattern_sample == "가)":
                hangul_list = ["가", "나", "다", "라", "마", "바", "사", "아", "자", "차", "카", "타", "파", "하"]
                if 1 <= counter <= len(hangul_list):
                    return f"{hangul_list[counter-1]})"
                return f"{counter})"
            elif pattern_sample == "⑴":
                # 원문자 번호: ①(0x2460) ~ ⑳(0x2473)
                if 1 <= counter <= 20:
                    return chr(0x2460 + counter - 1)
                return f"({counter})"
            elif pattern_sample == "㈎":
                # 원문자 한글: ㉮(0x326E)=1, ㉯=2 ...
                base = ord("㉮")
                if 1 <= counter <= 14:
                    return chr(base + counter - 1)
                return f"({counter})"
            else:
                # fallback: 패턴 그대로 사용
                return pattern_sample
        
        actual_number = make_number_from_pattern(pattern, counter)
        
        # 8. 번호 적용 (기존 번호 유지, 띄어쓰기/형식만 수정)
        try:
            # python-docx의 기본 목록 스타일 사용
            p.style = "List Number"
            # 들여쓰기 설정 (2타 × depth)
            p.paragraph_format.left_indent = Mm(base_indent_mm + 7.2 * depth)
            
            # 기존 번호가 있는 경우: 띄어쓰기만 정규화 (번호는 유지)
            existing_number = None
            body_text = text
            for old_pattern in scheme:
                if isinstance(old_pattern, str) and text.startswith(old_pattern):
                    # 기존 번호 패턴 매칭
                    existing_number = old_pattern
                    # 번호 뒤 공백 정규화 (1타 공백 보장)
                    remaining = text[len(old_pattern):]
                    if remaining and not remaining.startswith(" "):
                        # 공백이 없으면 추가
                        body_text = remaining.strip()
                        p.text = f"{old_pattern} {body_text}"
                    else:
                        # 공백이 있으면 그대로 유지 (띄어쓰기만 정규화)
                        body_text = remaining.strip()
                        p.text = f"{old_pattern} {body_text}" if body_text else old_pattern
                    break
            
            # 기존 번호가 없는 경우에만 새 번호 추가
            if existing_number is None:
                p.text = f"{actual_number} {text.lstrip()}"
        except:
            # 스타일이 없으면 텍스트에 직접 번호 추가 (fallback)
            # 기존 번호가 있으면 띄어쓰기만 수정
            existing_number = None
            for old_pattern in scheme:
                if isinstance(old_pattern, str) and text.startswith(old_pattern):
                    existing_number = old_pattern
                    remaining = text[len(old_pattern):].strip()
                    if remaining:
                        p.text = f"{old_pattern} {remaining}"
                    else:
                        p.text = old_pattern
                    break
            
            if existing_number is None:
                p.text = f"{actual_number} {text.lstrip()}"

def _normalize_spacing(doc, target: str):
    """공백 정규화: 중복 공백 제거, 항목 양끝 트림 (쉼표 뒤 공백은 강제하지 않음)"""
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        
        # 문단 텍스트 합치기
        full_text = "".join([r.text for r in p.runs])
        
        # 정규화
        # 1. 중복 공백 제거 (띄어쓰기 과다 방지)
        full_text = re.sub(r"\s+", " ", full_text)
        # 2. 양끝 트림
        full_text = full_text.strip()
        
        # runs 재분배 (첫 번째 run에 전체 텍스트, 나머지는 제거)
        if p.runs:
            p.runs[0].text = full_text
            for r in p.runs[1:]:
                r.text = ""
        else:
            p.text = full_text

def _normalize_punctuation(doc, target: str):
    """문장부호 통일: '–'/'~'/'…' 등"""
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        
        # 문단 텍스트 합치기
        full_text = "".join([r.text for r in p.runs])
        
        # 정규화
        # '–' → '-' (en-dash → hyphen)
        full_text = full_text.replace("–", "-")
        # '—' → '-' (em-dash → hyphen)
        full_text = full_text.replace("—", "-")
        # '…' → '...' (ellipsis → three dots)
        full_text = full_text.replace("…", "...")
        # '~' → '-' (tilde → hyphen, 선택적)
        # full_text = full_text.replace("~", "-")  # 주석 처리 (필요시 활성화)
        
        # runs 재분배
        if p.runs:
            p.runs[0].text = full_text
            for r in p.runs[1:]:
                r.text = ""
        else:
            p.text = full_text

def _normalize_date(doc, target: str, format_str: str):
    """날짜 형식 정규화 (YYYY. M. D. 형식으로 통일) - 중복 매칭 방지"""
    if not format_str: return
    
    # format_str 예: "YYYY년 M월 D일" 또는 "YYYY. M. D."
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        
        # 문단 텍스트 합치기
        full_text = "".join([r.text for r in p.runs])
        original_text = full_text
        
        # 날짜 패턴 정규화 (YYYY. M. D. 형식으로 통일)
        # 중복 매칭 방지를 위해 단계별로 처리하고, 각 단계에서 이미 처리된 부분은 제외
        
        # 1) 날짜 범위 처리 (먼저 처리하여 단일 날짜와 구분)
        # "2020. 11. 13(금) ∼ 11. 23(월)" → "2020. 11. 13.(금) ~ 11. 23.(월)"
        full_text = re.sub(r"∼", "~", full_text)  # ∼ → ~
        # 날짜 범위 패턴: 전체 범위를 한 번에 매칭
        def fix_date_range(match):
            y1, m1, d1, w1, m2, d2, w2 = match.groups()
            # 각 날짜에 마침표 추가
            result = f"{y1}. {m1}. {d1}."
            if w1:
                result += w1
            result += f" ~ {m2}. {d2}."
            if w2:
                result += w2
            return result
        full_text = re.sub(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})(\([^)]+\))?\s*~\s*(\d{1,2})\.\s*(\d{1,2})(\([^)]+\))?", 
                          fix_date_range, full_text)
        
        # 2) / → . 변환 (날짜 범위가 아닌 단일 날짜만)
        # "2020/ 12/ 22." → "2020. 12. 22."
        # 이미 점이 있는 날짜는 제외하기 위해 더 정확한 패턴 사용
        def fix_slash_date(match):
            y, m, d = match.groups()
            # 끝에 마침표가 없으면 추가
            return f"{y}. {m}. {d}."
        # / 형식 날짜를 찾되, 이미 . 형식으로 변환된 것은 제외
        full_text = re.sub(r"(\d{4})/\s*(\d{1,2})/\s*(\d{1,2})(?![\.\d])", fix_slash_date, full_text)
        
        # 3) 점 형식 정규화 (공백 일관성, 중복 점 제거)
        # "2020.12.22." → "2020. 12. 22."
        # "2020. 12. 22" → "2020. 12. 22." (끝 마침표 추가)
        # 중복 점 방지: 이미 처리된 날짜는 제외하기 위해 더 정확한 패턴 사용
        def fix_dot_date(match):
            y, m, d = match.groups()
            # 일(day)이 1-31 범위인지 확인 (중복 매칭 방지)
            if int(d) > 31:
                return match.group(0)  # 잘못된 매칭이면 원본 반환
            return f"{y}. {m}. {d}."
        # 점 형식 날짜 정규화 (공백 추가 및 끝 마침표 보장)
        # 패턴: YYYY. M. D 또는 YYYY.M.D (공백 유무)
        full_text = re.sub(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})(?![\.\d])", fix_dot_date, full_text)
        # 공백 없는 형식: "2020.12.22" → "2020. 12. 22."
        full_text = re.sub(r"(\d{4})\.(\d{1,2})\.(\d{1,2})(?![\.\d])", lambda m: f"{m.group(1)}. {m.group(2)}. {m.group(3)}." if int(m.group(3)) <= 31 else m.group(0), full_text)
        
        # 4) 중복 점 제거 (예: "2020. 12. 2.2." → "2020. 12. 22.")
        # 연속된 점과 숫자 패턴 제거
        full_text = re.sub(r"\.(\d)\.(\d)\.", r".\1\2.", full_text)  # ".2.2." → ".22."
        full_text = re.sub(r"\.(\d)\.(\d)(?![\.\d])", r".\1\2.", full_text)  # ".2.2" → ".22."
        
        # 5) 날짜와 기관명 분리 (예: "2020. 12. 22. 미디어운영팀" → "2020. 12. 22.\n미디어운영팀")
        # 날짜 뒤에 기관명이 붙어있으면 분리 (선택적)
        # 일단 날짜 형식만 정규화하고 기관명은 유지
        
        # 변경사항이 있으면 적용
        if full_text != original_text:
            # runs 재분배
            if p.runs:
                p.runs[0].text = full_text
                for r in p.runs[1:]:
                    r.text = ""
            else:
                p.text = full_text

def _set_paragraph_style(doc, target: str, style_name: str):
    """문단 스타일 설정 (Word 기본 스타일 이름 사용: Heading 1, Heading 2, Normal 등)"""
    if not style_name: return
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        try:
            # Word 기본 스타일 이름 사용 (Heading 1, Heading 2, Normal, BodyText 등)
            p.style = style_name
        except KeyError:
            # 스타일 이름이 없으면 무시
            continue
        except Exception:
            # 기타 오류도 무시
            pass

def _set_font_color(doc, target: str, color_hex: str):
    """폰트 색상 설정 (RGB hex 문자열, 예: "000000" = 검정)"""
    if not color_hex: return
    try:
        # hex 문자열을 RGBColor로 변환
        if len(color_hex) == 6:
            r = int(color_hex[0:2], 16)
            g = int(color_hex[2:4], 16)
            b = int(color_hex[4:6], 16)
            rgb_color = RGBColor(r, g, b)
        else:
            # 잘못된 형식이면 검정색 기본값
            rgb_color = RGBColor(0, 0, 0)
    except (ValueError, IndexError):
        rgb_color = RGBColor(0, 0, 0)  # 기본값: 검정
    
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        for r in p.runs:
            # python-docx에서 폰트 색상은 .rgb 속성에 할당해야 함
            r.font.color.rgb = rgb_color

def _set_bold(doc, target: str, bold: bool):
    """폰트 굵기 설정 (True = 굵게, False = 보통)"""
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        for r in p.runs:
            r.font.bold = bold

def _set_alignment(doc, target: str, alignment: str):
    """문단 정렬 설정 (center, left, right, justify)"""
    if not alignment: return
    alignment_map = {
        "center": WD_PARAGRAPH_ALIGNMENT.CENTER,
        "left": WD_PARAGRAPH_ALIGNMENT.LEFT,
        "right": WD_PARAGRAPH_ALIGNMENT.RIGHT,
        "justify": WD_PARAGRAPH_ALIGNMENT.JUSTIFY,
    }
    align_value = alignment_map.get(alignment.lower(), WD_PARAGRAPH_ALIGNMENT.LEFT)
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        p.paragraph_format.alignment = align_value

def _set_indent(doc, target: str, indent_dict: Dict[str, Any]):
    """문단 들여쓰기 설정 (level 기반: level * 7.2mm = 2타 단위)"""
    if not indent_dict: return
    left_mm = indent_dict.get("left_mm", 0)
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        p.paragraph_format.left_indent = Mm(left_mm)

def _set_margins(doc, value: dict):
    """
    문서 전체 여백 설정.
    value 예시: {"top_mm": 20, "bottom_mm": 15, "left_mm": 25, "right_mm": 25}
    """
    if not doc.sections:
        return
    
    margins = _normalize_margins(value)
    top_mm = margins["top_mm"]
    bottom_mm = margins["bottom_mm"]
    left_mm = margins["left_mm"]
    right_mm = margins["right_mm"]
    
    print(f"[DEBUG] applying margins (mm): top={top_mm}, bottom={bottom_mm}, left={left_mm}, right={right_mm}")
    
    for section in doc.sections:
        section.top_margin = Mm(top_mm)
        section.bottom_margin = Mm(bottom_mm)
        section.left_margin = Mm(left_mm)
        section.right_margin = Mm(right_mm)
