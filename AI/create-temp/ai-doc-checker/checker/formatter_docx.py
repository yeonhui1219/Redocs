# -*- coding: utf-8 -*-
from io import BytesIO
from typing import Dict, Any
import re
from docx import Document
from docx.shared import Pt, Mm, RGBColor
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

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
# 2) AST 기반 렌더링 함수들
# ──────────────────────────────────────────────────────────────────────────────

def _set_cell_border(cell, **borders):
    """
    셀 테두리 설정
    
    Args:
        cell: 테이블 셀 객체
        borders: 테두리 설정 dict
            예: top={"sz": 8, "val": "single", "color": "000000"}
    """
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = tcPr.first_child_found_in("w:tcBorders")
    if tcBorders is None:
        tcBorders = OxmlElement('w:tcBorders')
        tcPr.append(tcBorders)
    
    for edge in ("top", "bottom", "left", "right"):
        edge_data = borders.get(edge)
        if not edge_data:
            continue
        
        tag = qn(f"w:{edge}")
        element = tcBorders.find(tag)
        if element is None:
            element = OxmlElement(f"w:{edge}")
            tcBorders.append(element)
        
        for key, value in edge_data.items():
            element.set(qn(f"w:{key}"), str(value))


def render_table(
    doc: Document,
    header: list[str],
    rows: list[dict],
    rules: Dict[str, Any] = None,
    caption_title: str | None = None,
    table_index: int | None = None
):
    """
    마크다운 테이블을 DOCX 테이블로 변환 (공문서 스타일 적용)
    
    Args:
        doc: Document 객체
        header: 테이블 헤더 리스트
        rows: 데이터 행 리스트 (dict 형태)
        rules: 규칙 dict (table 설정 포함)
        caption_title: 캡션 제목 (선택)
        table_index: 표 번호 (선택)
    """
    if not header:
        return
    
    table_rules = (rules or {}).get("table", {})
    
    # 1) 표 캡션 (공문서 스타일: "표 1. 제목" 위에 붙이기)
    caption_cfg = table_rules.get("caption", {})
    if caption_cfg.get("enabled") and caption_title and table_index is not None:
        fmt = caption_cfg.get("format", "표 {index}. {title}")
        caption_text = fmt.format(index=table_index, title=caption_title)
        p = doc.add_paragraph(caption_text)
        # 캡션 스타일을 따로 두고 싶으면 여기서 p.style 지정
    
    # 2) 테이블 생성
    table = doc.add_table(rows=len(rows) + 1, cols=len(header))
    
    # 기본 격자 스타일 (공문서도 보통 전체 테두리 있음)
    try:
        table.style = "Table Grid"
    except Exception:
        # 스타일 없으면 그냥 넘어가고 직접 테두리 세팅에만 의존
        pass
    
    # 3) 테두리 규칙 적용
    border_cfg_outer = table_rules.get("border", {}).get("outer", {})
    border_cfg_inner = table_rules.get("border", {}).get("inner", {})
    
    # python-docx는 행/열 개념만 있으니까, 간단히 전체 셀에 같은 테두리 적용해도 무방
    if border_cfg_outer or border_cfg_inner:
        # 외부 테두리 설정 (기본값 사용)
        border_style = {
            "sz": int((border_cfg_outer.get("size_pt", 0.5) * 8)),  # Word 단위 보정용 (1/8pt 단위)
            "val": border_cfg_outer.get("style", "single"),
            "color": border_cfg_outer.get("color", "000000"),
        }
        
        for row in table.rows:
            for cell in row.cells:
                _set_cell_border(
                    cell,
                    top=border_style,
                    bottom=border_style,
                    left=border_style,
                    right=border_style,
                )
    
    # 4) 헤더 스타일 (공문서 느낌)
    header_cfg = table_rules.get("header", {})
    hdr_cells = table.rows[0].cells
    for j, col in enumerate(header):
        cell = hdr_cells[j]
        cell.text = col
        
        # 정렬
        if header_cfg.get("align") == "center":
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
        elif header_cfg.get("align") == "left":
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT
        elif header_cfg.get("align") == "right":
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
        
        # 굵기
        if header_cfg.get("bold", True):
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.bold = True
        
        # 배경색
        bg = header_cfg.get("bg_color")
        if bg:
            tc = cell._tc
            tcPr = tc.get_or_add_tcPr()
            shd = tcPr.first_child_found_in("w:shd")
            if shd is None:
                shd = OxmlElement('w:shd')
                tcPr.append(shd)
            shd.set(qn('w:fill'), bg)
    
    # 5) 본문 행
    body_cfg = table_rules.get("body", {})
    for i, row_data in enumerate(rows, start=1):
        cells = table.rows[i].cells
        for j, col in enumerate(header):
            cell = cells[j]
            cell.text = str(row_data.get(col, ""))
            
            for paragraph in cell.paragraphs:
                # 정렬
                if body_cfg.get("align") == "center":
                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                elif body_cfg.get("align") == "left":
                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT
                elif body_cfg.get("align") == "right":
                    paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
                
                # 폰트 / 크기
                for run in paragraph.runs:
                    if body_cfg.get("font"):
                        run.font.name = body_cfg["font"]
                        # 한글 폰트 설정
                        try:
                            rPr = run.element.rPr
                            if rPr is None:
                                rPr = run.element._add_rPr()  # type: ignore
                            rFonts = rPr.rFonts
                            if rFonts is None:
                                rFonts = rPr._add_rPr().rFonts  # type: ignore
                            rFonts.set(qn("w:eastAsia"), body_cfg["font"])
                        except Exception:
                            pass
                    
                    if body_cfg.get("size_pt"):
                        size_pt = _normalize_font_size(body_cfg["size_pt"])
                        run.font.size = Pt(size_pt)


def render_meta(doc: Document, key: str, value: str):
    """
    메타데이터 렌더링 (key: value 형식, key만 bold)
    
    Args:
        doc: Document 객체
        key: 메타 키
        value: 메타 값
    """
    p = doc.add_paragraph()
    run_key = p.add_run(f"{key}: ")
    run_key.bold = True
    p.add_run(value)


def render_summary(doc: Document, text: str):
    """
    요약 렌더링
    
    Args:
        doc: Document 객체
        text: 요약 텍스트
    """
    p = doc.add_paragraph(f"요약: {text}")
    # 필요시 스타일 적용 가능


def render_labeled_paragraph(doc: Document, node: Dict[str, Any], rules: Dict[str, Any] = None):
    """
    라벨+본문 형식 문단 렌더링 (예: "핵심 요약: ...")
    
    ★ 6번 결론 섹션의 "핵심 요약:", "향후 추진 방향:", "요청 사항:" 전용 렌더러
    - Normal 스타일 강제 (Heading 스타일 상속 절대 방지)
    - typography.body.size_pt / font 기준으로 완전히 고정
    - 레이블만 Bold, 나머지는 일반 텍스트
    
    Args:
        doc: Document 객체
        node: AST 노드 (label, text 필드 포함)
        rules: 규칙 dict (typography.body 설정 포함)
    """
    body_font_cfg = (rules or {}).get("typography", {}).get("body", {})
    size_pt = body_font_cfg.get("size_pt", 11)
    font_name = body_font_cfg.get("font", "맑은 고딕")
    
    label = node.get("label", "")
    text = node.get("text", "")
    
    # ★ Heading 말고 Normal 스타일로 강제 (스타일 상속을 믿지 않고 직접 강제)
    p = doc.add_paragraph(style="Normal")
    
    # 1) 레이블: Bold + 본문 크기 (직접 강제)
    if label:
        r_label = p.add_run(f"{label}: ")
        r_label.bold = True
        if font_name:
            r_label.font.name = font_name
            # 한글 폰트 설정
            try:
                rPr = r_label.element.rPr
                if rPr is None:
                    rPr = r_label.element._add_rPr()  # type: ignore
                rFonts = rPr.rFonts
                if rFonts is None:
                    rFonts = rPr._add_rPr().rFonts  # type: ignore
                rFonts.set(qn("w:eastAsia"), font_name)
            except Exception:
                pass
        if size_pt:
            size_pt_normalized = _normalize_font_size(size_pt)
            r_label.font.size = Pt(size_pt_normalized)
    
    # 2) 내용: Bold X + 본문 크기 (직접 강제)
    if text:
        r_body = p.add_run(text)
        if font_name:
            r_body.font.name = font_name
            # 한글 폰트 설정
            try:
                rPr = r_body.element.rPr
                if rPr is None:
                    rPr = r_body.element._add_rPr()  # type: ignore
                rFonts = rPr.rFonts
                if rFonts is None:
                    rFonts = rPr._add_rPr().rFonts  # type: ignore
                rFonts.set(qn("w:eastAsia"), font_name)
            except Exception:
                pass
        if size_pt:
            size_pt_normalized = _normalize_font_size(size_pt)
            r_body.font.size = Pt(size_pt_normalized)


def render_section_header(doc: Document, level: int, text: str, rules: Dict[str, Any] = None):
    """
    섹션 헤더 렌더링
    
    Args:
        doc: Document 객체
        level: 헤더 레벨 (1, 2, 3)
        text: 헤더 텍스트
        rules: 규칙 dict (typography.heading 설정 포함)
    """
    p = doc.add_paragraph(text)
    
    # Word 기본 스타일 적용
    if level == 1:
        p.style = "Heading 1"
    elif level == 2:
        p.style = "Heading 2"
    else:
        p.style = "Heading 3"
    
    # rules.json의 typography.heading 설정 적용
    if rules:
        heading_rules = rules.get("typography", {}).get("heading", {})
        h_key = f"h{level}"
        h_config = heading_rules.get(h_key, {})
        
        # 폰트
        if h_config.get("font"):
            for run in p.runs:
                run.font.name = h_config["font"]
                # 한글 폰트 설정
                try:
                    rPr = run.element.rPr
                    if rPr is None:
                        rPr = run.element._add_rPr()  # type: ignore
                    rFonts = rPr.rFonts
                    if rFonts is None:
                        rFonts = rPr._add_rPr().rFonts  # type: ignore
                    rFonts.set(qn("w:eastAsia"), h_config["font"])
                except Exception:
                    pass
        
        # 크기
        if h_config.get("size_pt"):
            size_pt = _normalize_font_size(h_config["size_pt"])
            for run in p.runs:
                run.font.size = Pt(size_pt)
        
        # 굵기 - 기본값 True로 강제
        if "bold" in h_config:
            for run in p.runs:
                run.bold = bool(h_config["bold"])
        else:
            # rules에 안 써 있으면 기본은 굵게
            for run in p.runs:
                run.bold = True


def render_from_ast(doc: Document, ast: list[dict], rules: Dict[str, Any] = None):
    """
    AST 노드 리스트를 기반으로 DOCX 문단 생성
    
    Args:
        doc: Document 객체
        ast: AST 노드 리스트
        rules: 규칙 dict (typography.heading 설정 포함)
    """
    heading_rules = rules.get("typography", {}).get("heading", {}) if rules else {}
    
    for node in ast:
        kind = node.get("kind")
        
        # 디버깅: 6번 결론 관련 labeled 노드 로깅
        if "핵심 요약" in node.get("label", "") or "핵심 요약" in node.get("text", "") or \
           "향후 추진 방향" in node.get("label", "") or "향후 추진 방향" in node.get("text", "") or \
           "요청 사항" in node.get("label", "") or "요청 사항" in node.get("text", ""):
            print(f"[DEBUG render_from_ast] labeled 노드 감지: kind={kind}, label={node.get('label', '')}, text={node.get('text', '')[:50]}...")
        
        if kind == "title":
            p = doc.add_paragraph(node["text"])
            p.style = "Title"  # 또는 커스텀 스타일
        elif kind == "summary":
            render_summary(doc, node["text"])
        elif kind == "meta_key_value":
            render_meta(doc, node.get("key", ""), node.get("value", ""))
        elif kind == "section_title":
            level = node.get("level", 1)
            render_section_header(doc, level, node["text"], rules=rules)
        elif kind == "subsection_title":
            level = node.get("level", 2)
            render_section_header(doc, level, node["text"], rules=rules)
        elif kind == "labeled":
            print(f"[DEBUG render_from_ast] render_labeled_paragraph 호출: label={node.get('label', '')}, text={node.get('text', '')[:50]}...")
            render_labeled_paragraph(doc, node, rules=rules)
        elif kind == "paragraph" or kind == "body":
            doc.add_paragraph(node["text"])
        elif kind == "bullet_item":
            p = doc.add_paragraph(node["text"], style="List Bullet")
        elif kind == "table":
            render_table(
                doc,
                header=node.get("header", []),
                rows=node.get("rows", []),
                rules=rules,
                caption_title=node.get("title"),      # 있다면
                table_index=node.get("index_in_doc"), # 없다면 None
            )


def doc_to_bytes(doc: Document) -> bytes:
    """
    Document를 bytes로 변환
    
    Args:
        doc: Document 객체
    
    Returns:
        DOCX 파일 바이트
    """
    bio = BytesIO()
    doc.save(bio)
    bio.seek(0)
    return bio.getvalue()

# ──────────────────────────────────────────────────────────────────────────────
# 2-1) Plan 적용 메인 함수
# ──────────────────────────────────────────────────────────────────────────────

def apply_plan_to_docx(input_docx: bytes, plan: Dict[str, Any]) -> bytes:
    # plan에서 rules 가져오기
    rules = plan.get("rules", {})
    
    # AST 기반 렌더링이 있으면 새 DOCX 생성
    if "ast" in plan and plan.get("ast") and plan["ast"].get("sections"):
        # AST 기반으로 새 DOCX 생성
        doc = Document()
        render_from_ast(doc, plan["ast"]["sections"], rules=rules)
        # 새 DOCX를 input으로 사용
        input_docx = doc_to_bytes(doc)
        doc = Document(BytesIO(input_docx))
    else:
        # 기존 로직: input_docx 사용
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
        elif action == "set_paragraph_spacing":
            if not value or not isinstance(value, dict):
                skip_reason = "value is not dict or empty"
            else:
                _set_paragraph_spacing(doc, target, value)
                applied += 1
                action_counts[action]["applied"] += 1
        elif action == "set_first_line_indent":
            if not value or not isinstance(value, dict):
                skip_reason = "value is not dict or empty"
            else:
                _set_first_line_indent(doc, target, value)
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

def _set_paragraph_spacing(doc, target: str, spacing_dict: Dict[str, Any]):
    """문단 앞뒤 간격 설정"""
    if not spacing_dict: return
    space_before = spacing_dict.get("space_before")
    space_after = spacing_dict.get("space_after")
    
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        if space_before is not None:
            p.paragraph_format.space_before = Pt(space_before)
        if space_after is not None:
            p.paragraph_format.space_after = Pt(space_after)

def _set_first_line_indent(doc, target: str, indent_dict: Dict[str, Any]):
    """첫 줄 들여쓰기 설정 (본문 첫 줄만 들여쓰기)"""
    if not indent_dict: return
    cm = indent_dict.get("cm")
    if cm is None:
        return
    
    from docx.shared import Cm
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        p.paragraph_format.first_line_indent = Cm(cm)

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
