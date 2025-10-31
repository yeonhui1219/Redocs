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
    
    # 새로운 구조 지원: font, fonts_by_style, styles.body_text 등
    base_font = rules.get('font', {})
    fonts_by_style = rules.get('fonts_by_style', {})
    styles = rules.get('styles', {})
    fonts_by_script = rules.get('fonts_by_script', {})
    
    # 기본 폰트 이름 (fonts_by_script.KR > font.name > 기본값)
    default_font_name = (
        fonts_by_script.get('KR', {}).get('name') or 
        base_font.get('name') or 
        "맑은 고딕"
    )
    # Unknown 처리
    if default_font_name == "Unknown":
        default_font_name = base_font.get('name') or "맑은 고딕"
    
    # BodyText 폰트 정보
    body_text_style = fonts_by_style.get('BodyText', {})
    body_text_config = styles.get('body_text', {})
    
    body_font_name = body_text_style.get('name') or default_font_name
    if body_font_name == "Unknown":
        body_font_name = default_font_name
    
    # 본문 크기 우선순위: styles.body_text.size > styles.body_text.font_size > base_font.size
    # ⚠️ fonts_by_style.BodyText.size는 비정상적으로 작은 값(1pt)이 있을 수 있으므로 사용하지 않음
    body_font_size = (
        body_text_config.get('size') or 
        body_text_config.get('font_size') or 
        base_font.get('size', 10)
    )
    
    # 최종 안전장치: 8pt 미만이면 기본값 10pt로 설정
    if body_font_size < 8:
        body_font_size = 10
    
    # 디버깅 출력
    if body_text_style.get('size', 0) < 8:
        print(f"   [경고] fonts_by_style.BodyText.size({body_text_style.get('size')}pt)는 너무 작아서 무시하고, 본문 크기 {body_font_size}pt를 사용합니다.")
    
    # Heading1 폰트 정보
    heading1_style = fonts_by_style.get('Heading1', {})
    heading1_config = styles.get('heading1', {})
    
    heading1_font_name = heading1_style.get('name') or default_font_name
    if heading1_font_name == "Unknown":
        heading1_font_name = default_font_name
    heading1_font_size = heading1_config.get('font_size') or heading1_style.get('size', 26)
    
    # Word 출력용 기본 스타일
    docx_style = {
        "meta": {
            "font": {
                "name": body_font_name,
                "size": body_font_size,
                "bold": False
            },
            "para": {"align": "LEFT", "spacing_before": 0, "spacing_after": 0}
        },
        "Heading1": {
            "font": {
                "name": heading1_font_name,
                "size": heading1_font_size,
                "bold": heading1_config.get('bold', True)
            },
            "para": {
                "align": heading1_config.get('align', 'LEFT').upper(),
                "spacing_before": 8,
                "spacing_after": 4
            }
        },
        "BodyText": {
            "font": {
                "name": body_font_name,
                "size": body_font_size,
                "bold": body_text_config.get('bold', False)
            },
            "para": {
                "align": body_text_config.get('align', 'JUSTIFY').upper(),
                "spacing_before": 0,
                "spacing_after": 3
            }
        },
        "List": {
            "font": {
                "name": body_font_name,
                "size": body_font_size,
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
        print(f"[완료] Word 파일 생성: {path}")
    except Exception as e:
        print(f"[오류] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()


