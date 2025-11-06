"""
JSON 규칙과 텍스트를 이용해 Word 문서(.docx) 생성
"""
import json
import re
from pathlib import Path
from typing import Dict, Any

try:
    from docx import Document
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

from converter.text_normalizer import TextNormalizer


def apply_paragraph_style(p, style: Dict[str, Any]):
    """문단 스타일 적용"""
    if not style:
        return
    
    # 폰트 스타일 적용
    if 'font' in style:
        font_config = style['font']
        for run in p.runs:
            font = run.font
            if 'name' in font_config:
                font.name = font_config['name']
                # 동아시아 폰트 지정(한글 적용)
                try:
                    rFonts = run._element.rPr.rFonts
                except AttributeError:
                    # rPr가 없으면 생성되도록 run.bold 등 속성 접근 유도
                    run.bold = run.bold  # no-op to ensure rPr exists
                    rFonts = getattr(run._element.rPr, 'rFonts', None)
                if rFonts is not None:
                    rFonts.set(qn('w:eastAsia'), font_config['name'])
                    rFonts.set(qn('w:ascii'), font_config['name'])
                    rFonts.set(qn('w:hAnsi'), font_config['name'])
            if 'size' in font_config:
                font.size = Pt(font_config['size'])
            if font_config.get('bold'):
                run.bold = True
            else:
                run.bold = False
    
    # 문단 정렬/간격/들여쓰기 적용
    if 'para' in style:
        para_config = style['para']
        align = para_config.get('align', 'LEFT')
        
        if align == "CENTER":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif align == "RIGHT":
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        elif align == "JUSTIFY":
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT

        pf = p.paragraph_format
        # 간격(포인트 기준)
        if 'spacing_before' in para_config:
            try:
                pf.space_before = Pt(para_config['spacing_before'])
            except Exception:
                pass
        if 'spacing_after' in para_config:
            try:
                pf.space_after = Pt(para_config['spacing_after'])
            except Exception:
                pass
        # 들여쓰기(포인트 기준)
        if 'indent' in para_config:
            try:
                pf.left_indent = Pt(para_config['indent'])
            except Exception:
                pass
        if 'first_line_indent' in para_config:
            try:
                pf.first_line_indent = Pt(para_config['first_line_indent'])
            except Exception:
                pass


def load_style_rules(rules_path: str) -> Dict[str, Dict[str, Any]]:
    """rules.json에서 Word 스타일 규칙 생성 (base_public_v5.json의 typography 섹션 지원)"""
    with open(rules_path, 'r', encoding='utf-8') as f:
        rules = json.load(f)
    
    # 기본값
    default_font_name = "맑은 고딕"
    default_font_size = 11
    body_size = 11
    title_size = 13
    table_size = 10
    footnote_size = 9
    title_bold = True
    title_align = "CENTER"
    
    # typography 섹션에서 정보 추출 (base_public_v5.json)
    if 'typography' in rules:
        typo = rules['typography']
        
        # 본문
        if 'body' in typo and isinstance(typo['body'], dict):
            body = typo['body']
            body_font = body.get('font')
            if body_font:
                default_font_name = body_font if isinstance(body_font, str) else body_font.get('name', default_font_name)
            if 'size_pt' in body:
                size_val = body.get('size_pt')
                if isinstance(size_val, (int, float)):
                    body_size = int(size_val)
                elif isinstance(size_val, list) and len(size_val) > 0:
                    body_size = int(size_val[0])
        
        # 제목
        if 'title' in typo and isinstance(typo['title'], dict):
            title_info = typo['title']
            if 'size_pt' in title_info:
                title_size_val = title_info['size_pt']
                if isinstance(title_size_val, list) and len(title_size_val) > 0:
                    title_size = int(title_size_val[0])
                elif isinstance(title_size_val, (int, float)):
                    title_size = int(title_size_val)
            if 'font' in title_info:
                title_font_val = title_info['font']
                if isinstance(title_font_val, str):
                    if 'Bold' in title_font_val or 'bold' in title_font_val.lower():
                        title_bold = True
            if 'alignment' in title_info:
                align_val = title_info['alignment'].upper()
                if align_val == "CENTER":
                    title_align = "CENTER"
                elif align_val == "RIGHT":
                    title_align = "RIGHT"
        
        # 표
        if 'table' in typo and isinstance(typo['table'], dict):
            table_info = typo['table']
            if 'size_pt' in table_info:
                table_size_val = table_info['size_pt']
                if isinstance(table_size_val, (int, float)):
                    table_size = int(table_size_val)
                elif isinstance(table_size_val, list) and len(table_size_val) > 0:
                    table_size = int(table_size_val[0])
        
        # 각주
        if 'footnote' in typo and isinstance(typo['footnote'], dict):
            footnote_info = typo['footnote']
            if 'size_pt' in footnote_info:
                footnote_size_val = footnote_info['size_pt']
                if isinstance(footnote_size_val, (int, float)):
                    footnote_size = int(footnote_size_val)
                elif isinstance(footnote_size_val, list) and len(footnote_size_val) > 0:
                    footnote_size = int(footnote_size_val[0])
    
    # 구형 호환 (fonts 섹션)
    fonts = rules.get('fonts', {})
    if fonts and not ('typography' in rules):
        default_font_name = fonts.get("body", {}).get("name", default_font_name)
    
    # Word 출력용 기본 스타일
    docx_style = {
        "meta": {
            "font": {
                "name": default_font_name,
                "size": body_size,
                "bold": False
            },
            "para": {"align": "LEFT", "spacing_before": 0, "spacing_after": 0}
        },
        "Heading1": {
            "font": {
                "name": default_font_name,
                "size": title_size,
                "bold": title_bold
            },
            "para": {"align": title_align, "spacing_before": 8, "spacing_after": 4}
        },
        "BodyText": {
            "font": {
                "name": default_font_name,
                "size": body_size,
                "bold": False
            },
            "para": {"align": "JUSTIFY", "spacing_before": 0, "spacing_after": 3}
        },
        "List": {
            "font": {
                "name": default_font_name,
                "size": body_size,
                "bold": False
            },
            "para": {"align": "LEFT", "indent": 20, "spacing_after": 2},
            "bullet": "•"
        },
        "Table": {
            "font": {
                "name": default_font_name,
                "size": table_size,
                "bold": False
            },
            "para": {"align": "LEFT", "spacing_before": 0, "spacing_after": 0}
        },
        "Footnote": {
            "font": {
                "name": default_font_name,
                "size": footnote_size,
                "bold": False
            },
            "para": {"align": "LEFT", "spacing_before": 0, "spacing_after": 0}
        }
    }
    return docx_style


def json_to_docx(
    normalized_json_path: str,
    base_rules_path: str,
    out_docx_path: str
) -> str:
    """normalized.json을 읽어 base_public_v5.json 스타일 적용하여 DOCX 생성"""
    if not DOCX_AVAILABLE:
        raise ImportError("python-docx가 설치되어 있지 않습니다. 설치: pip install python-docx")
    
    # normalized.json 읽기
    with open(normalized_json_path, 'r', encoding='utf-8') as f:
        normalized_data = json.load(f)
    
    # base_rules_path에서 스타일 규칙 로드
    style_rules = load_style_rules(base_rules_path)
    
    # base_rules_path에서 layout_settings 읽기
    with open(base_rules_path, 'r', encoding='utf-8') as f:
        base_rules = json.load(f)
    
    layout_settings = base_rules.get('layout_settings', {})
    typography = base_rules.get('typography', {})
    
    doc = Document()
    
    # 문서 기본 스타일(Normal)에 본문 폰트 및 줄 간격 반영
    try:
        normal = doc.styles['Normal']
        body_font = style_rules.get('BodyText', {}).get('font', {})
        if body_font:
            normal.font.name = body_font.get('name', '맑은 고딕')
            normal.font.size = Pt(body_font.get('size', 11))
            # 동아시아 폰트 지정
            try:
                rPr = normal._element.rPr
                if rPr is not None and getattr(rPr, 'rFonts', None) is not None:
                    rPr.rFonts.set(qn('w:eastAsia'), body_font.get('name', '맑은 고딕'))
                    rPr.rFonts.set(qn('w:ascii'), body_font.get('name', '맑은 고딕'))
                    rPr.rFonts.set(qn('w:hAnsi'), body_font.get('name', '맑은 고딕'))
            except Exception:
                pass
        
        # 줄 간격 적용
        line_spacing = typography.get('line_spacing', {})
        if line_spacing and 'percentage' in line_spacing:
            spacing_val = line_spacing['percentage'] / 100.0  # 160% -> 1.6
            try:
                normal.paragraph_format.line_spacing = spacing_val
            except Exception:
                pass
    except Exception:
        pass
    
    # 페이지 설정 (A4, 여백)
    try:
        from docx.shared import Mm
        section = doc.sections[0]
        if 'margins_mm' in layout_settings:
            margins = layout_settings['margins_mm']
            section.top_margin = Mm(margins.get('top', 20))
            section.bottom_margin = Mm(margins.get('bottom', 15))
            section.left_margin = Mm(margins.get('left', 25))
            section.right_margin = Mm(margins.get('right', 25))
    except Exception:
        pass
    
    # 메타 정보 추가
    meta = normalized_data.get('meta', {})
    if meta.get('recipient'):
        p = doc.add_paragraph()
        run = p.add_run(f"수신: {meta['recipient']}")
        apply_paragraph_style(p, style_rules.get('meta', style_rules['BodyText']))
    
    if meta.get('title'):
        p = doc.add_paragraph()
        run = p.add_run(meta['title'])
        apply_paragraph_style(p, style_rules.get('Heading1', style_rules['BodyText']))
    
    # 본문 처리
    body = normalized_data.get('body', [])
    for item in body:
        item_type = item.get('type', 'paragraph')
        text = item.get('text', '')
        
        if not text:
            continue
        
        p = doc.add_paragraph()
        
        if item_type == 'item':
            # 항목 (가. 나. 등)
            label = item.get('label', '')
            run = p.add_run(f"{label} {text}")
            apply_paragraph_style(p, style_rules.get('BodyText', {}))
        elif item_type == 'subitem':
            # 하위 항목 (1), 2) 등)
            label = item.get('label', '')
            run = p.add_run(f"{label} {text}")
            apply_paragraph_style(p, style_rules.get('BodyText', {}))
        elif item_type == 'list_item':
            # 목록 항목
            bullet = item.get('bullet', '•')
            run = p.add_run(f"{bullet} {text}")
            apply_paragraph_style(p, style_rules.get('List', style_rules['BodyText']))
        else:
            # 일반 문단
            run = p.add_run(text)
            apply_paragraph_style(p, style_rules.get('BodyText', {}))
    
    # 붙임 추가
    attachments = normalized_data.get('attachments', [])
    if attachments:
        doc.add_paragraph()  # 빈 줄
        p = doc.add_paragraph()
        attach_text = "붙임"
        for i, attach in enumerate(attachments):
            if i > 0:
                attach_text += ", "
            attach_text += attach.get('title', f"{i+1}")
        run = p.add_run(attach_text)
        apply_paragraph_style(p, style_rules.get('Footnote', style_rules['BodyText']))
    
    # 끝 마커 추가
    ending = normalized_data.get('ending', '')
    if ending:
        p = doc.add_paragraph()
        run = p.add_run(ending)
        apply_paragraph_style(p, style_rules.get('BodyText', {}))
    
    doc.save(out_docx_path)
    return out_docx_path


def main():
    import sys
    if len(sys.argv) < 4:
        print("사용: python -m converter.json_to_docx <normalized.json> <base_rules.json> <output.docx>")
        sys.exit(1)
    normalized_json_path = sys.argv[1]
    base_rules_path = sys.argv[2]
    out_docx_path = sys.argv[3]
    try:
        path = json_to_docx(normalized_json_path, base_rules_path, out_docx_path)
        print(f"✅ Word 파일 생성: {path}")
    except Exception as e:
        print(f"❌ 오류: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()


