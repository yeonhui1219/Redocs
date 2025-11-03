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
    """rules.json에서 Word 스타일 규칙 생성"""
    with open(rules_path, 'r', encoding='utf-8') as f:
        rules = json.load(f)
    
    # 기본 폰트 정보 추출 (여러 경로 시도)
    default_font_name = "맑은 고딕"
    default_font_size = 11
    
    # 1순위: rules['font'] (단수) - custom_rules에서 추출된 폰트
    if 'font' in rules and isinstance(rules['font'], dict):
        font_info = rules['font']
        default_font_name = font_info.get('name', default_font_name)
        default_font_size = font_info.get('size', default_font_size)
    
    # 2순위: rules['typography']['body']['font'] - base_public_v4.json 구조
    elif 'typography' in rules:
        typo = rules['typography']
        if 'body' in typo and isinstance(typo['body'], dict):
            body_font = typo['body'].get('font')
            if body_font:
                default_font_name = body_font if isinstance(body_font, str) else body_font.get('name', default_font_name)
    
    # 3순위: rules['fonts']['body'] (구형 호환)
    elif 'fonts' in rules:
        fonts = rules['fonts']
        if 'body' in fonts and isinstance(fonts['body'], dict):
            default_font_name = fonts['body'].get('name', default_font_name)
    
    # 스타일별 폰트 크기 추출
    styles = rules.get('styles', {})
    
    heading1_size = default_font_size + 3
    heading2_size = default_font_size + 2
    heading3_size = default_font_size
    body_size = default_font_size
    
    if isinstance(styles, dict):
        if 'heading1' in styles and isinstance(styles['heading1'], dict):
            h1 = styles['heading1']
            heading1_size = h1.get('font_size', heading1_size)
        if 'heading2' in styles and isinstance(styles['heading2'], dict):
            h2 = styles['heading2']
            heading2_size = h2.get('font_size', heading2_size)
        if 'heading3' in styles and isinstance(styles['heading3'], dict):
            h3 = styles['heading3']
            heading3_size = h3.get('font_size', heading3_size)
        if 'body_text' in styles and styles['body_text'] is not None:
            body_text = styles['body_text']
            if isinstance(body_text, dict):
                body_size = body_text.get('font_size', body_text.get('size', body_size))
    
    # body_text 폰트 크기가 없으면 기본 폰트 크기 사용
    if body_size == default_font_size:
        # styles.body_text.font_size 또는 fonts_by_style 확인
        fonts_by_style = rules.get('fonts_by_style')
        if fonts_by_style and 'BodyText' in fonts_by_style:
            body_style = fonts_by_style['BodyText']
            if isinstance(body_style, dict):
                body_size = body_style.get('size', body_style.get('font_size', body_size))
        # styles.body_text 직접 확인
        if isinstance(styles, dict) and 'body_text' in styles:
            body_text = styles['body_text']
            if isinstance(body_text, dict):
                body_size = body_text.get('font_size', body_text.get('size', body_size))
    
    # 안전성 체크: 폰트 크기가 너무 작으면 최소값 보정
    if body_size < 8:
        body_size = max(8, default_font_size if default_font_size >= 8 else 10)
    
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
                "size": heading1_size,
                "bold": styles.get('heading1', {}).get('bold', True) if isinstance(styles, dict) else True
            },
            "para": {
                "align": styles.get('heading1', {}).get('align', 'LEFT').upper() if isinstance(styles, dict) else "LEFT",
                "spacing_before": 8,
                "spacing_after": 4
            }
        },
        "Heading2": {
            "font": {
                "name": default_font_name,
                "size": heading2_size,
                "bold": styles.get('heading2', {}).get('bold', True) if isinstance(styles, dict) else True
            },
            "para": {
                "align": styles.get('heading2', {}).get('align', 'LEFT').upper() if isinstance(styles, dict) else "LEFT",
                "spacing_before": 6,
                "spacing_after": 3
            }
        },
        "Heading3": {
            "font": {
                "name": default_font_name,
                "size": heading3_size,
                "bold": styles.get('heading3', {}).get('bold', True) if isinstance(styles, dict) else True
            },
            "para": {
                "align": styles.get('heading3', {}).get('align', 'LEFT').upper() if isinstance(styles, dict) else "LEFT",
                "spacing_before": 4,
                "spacing_after": 2
            }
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
        }
    }
    return docx_style


def json_to_docx(
    rules_path: str,
    text_path: str,
    out_path: str,
    use_normalizer: bool = True
) -> str:
    """JSON 규칙과 텍스트를 이용해 DOCX 생성"""
    if not DOCX_AVAILABLE:
        raise ImportError("python-docx가 설치되어 있지 않습니다. 설치: pip install python-docx")
    
    with open(text_path, 'r', encoding='utf-8') as f:
        raw_text = f.read()
    
    text = raw_text
    if use_normalizer:
        normalizer = TextNormalizer()
        text = normalizer.normalize_text_for_rules(raw_text)
    
    style_rules = load_style_rules(rules_path)
    doc = Document()

    # 문서 기본 스타일(Normal)에 본문 폰트 반영
    try:
        normal = doc.styles['Normal']
        body_font = style_rules.get('BodyText', {}).get('font', {})
        if body_font:
            normal.font.name = body_font.get('name', '맑은 고딕')
            normal.font.size = Pt(body_font.get('size', 10))
            # 동아시아 폰트 지정
            try:
                rPr = normal._element.rPr
                if rPr is not None and getattr(rPr, 'rFonts', None) is not None:
                    rPr.rFonts.set(qn('w:eastAsia'), body_font.get('name', '맑은 고딕'))
                    rPr.rFonts.set(qn('w:ascii'), body_font.get('name', '맑은 고딕'))
                    rPr.rFonts.set(qn('w:hAnsi'), body_font.get('name', '맑은 고딕'))
            except Exception:
                pass
    except Exception:
        pass
    
    for line in text.splitlines():
        line = line.strip()
        if not line:
            doc.add_paragraph()
            continue
        
        # 간단한 스타일 판단(정규화 사용 시 더 정확)
        if line.startswith("보고서명:") or any(k in line for k in ['부서', '작성자', '작성일자']):
            style_type = "meta"
        elif re.match(r'^\d+\.', line):
            style_type = "Heading1"
        elif line.startswith('-') or line.startswith('•'):
            style_type = "List"
        else:
            style_type = "BodyText"
        
        p = doc.add_paragraph()
        run = p.add_run(line)
        # 먼저 스타일 적용(폰트/문단) 후 키워드 강조
        apply_paragraph_style(p, style_rules.get(style_type, style_rules['BodyText']))
        
        # 특정 키워드 강조
        if style_type != 'Heading1':
            for run in p.runs:
                if any(kw in run.text for kw in ['Redocs', 'AI']):
                    run.bold = True
    
    doc.save(out_path)
    return out_path


def main():
    import sys
    if len(sys.argv) < 4:
        print("사용: python -m converter.json_to_docx <rules.json> <input.txt> <output.docx>")
        sys.exit(1)
    rules_path, text_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    try:
        path = json_to_docx(rules_path, text_path, out_path, use_normalizer=True)
        print(f"✅ Word 파일 생성: {path}")
    except Exception as e:
        print(f"❌ 오류: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()


