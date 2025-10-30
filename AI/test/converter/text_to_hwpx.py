"""텍스트 파일에 규칙을 적용하여 HWPX 파일로 변환"""
import json
import re
from typing import Dict, Any, List
from converter.json_to_hwpx import convert_json_to_hwpx
from analyzer.rules import DocumentRules
from converter.template_filler import apply_formatting_with_template


def apply_rules_to_text(text_path: str, rules_path: str, output_path: str, template_json_path: str = None):
    """
    텍스트 파일에 규칙을 적용하여 HWPX 파일 생성
    
    Args:
        text_path: 입력 텍스트 파일 경로
        rules_path: 규칙 JSON 파일 경로
        output_path: 출력 HWPX 파일 경로
        template_json_path: 템플릿 JSON 파일 경로 (선택사항)
    """
    # 1. 텍스트 파일 읽기
    with open(text_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 2. 규칙 로드
    with open(rules_path, 'r', encoding='utf-8') as f:
        rules = json.load(f)
    
    # 3. 템플릿 로드 (있으면)
    template_json = None
    if template_json_path:
        with open(template_json_path, 'r', encoding='utf-8') as f:
            template_json = json.load(f)
    
    # 4. 규칙 적용하여 JSON 구조 생성
    json_structure = apply_formatting_rules(content, rules, template_json)
    
    # 5. JSON 파일로 저장 (디버깅용)
    json_output_path = output_path.replace('.hwpx', '.json')
    with open(json_output_path, 'w', encoding='utf-8') as f:
        json.dump(json_structure, f, ensure_ascii=False, indent=2)
    print(f"[JSON 생성 완료] {json_output_path}")
    
    # 6. JSON을 HWPX로 변환
    convert_json_to_hwpx(json_structure, output_path)
    
    print(f"[HWPX 생성 완료] {output_path}")


def apply_formatting_rules(text: str, rules: Dict[str, Any], template_json: Dict[str, Any] = None) -> Dict[str, Any]:
    """
    텍스트에 서식 규칙 적용 (템플릿 기반)
    
    Args:
        text: 원본 텍스트
        rules: 적용할 규칙들
        template_json: 유효한 HWPX의 JSON 구조 (템플릿)
        
    Returns:
        HWPX JSON 구조
    """
    # 템플릿이 있으면 그것 사용, 없으면 기존 방식
    if template_json:
        return apply_formatting_with_template(text, template_json)
    
    # 규칙 객체로 변환
    doc_rules = DocumentRules.from_dict(rules)
    
    # 1단계: 금칙어 치환
    if doc_rules.replacements:
        for word, replacement in zip(doc_rules.replacements.forbidden_words, 
                                     doc_rules.replacements.recommended_words):
            text = text.replace(word, replacement)
    
    # 2단계: 정규식 치환 (공백, 마침표 등)
    if doc_rules.replacements:
        for rule in doc_rules.replacements.replacements:
            text = re.sub(rule['pattern'], rule['replacement'], text)
    
    # 3단계: 텍스트를 문단으로 분리
    paragraphs = [p.strip() for p in text.split('\n') if p.strip()]
    
    # 4단계: 문단 타입 판단 및 스타일 적용
    hwpx_paragraphs = []
    for i, para in enumerate(paragraphs):
        # 제목 판단
        is_heading1 = len(para) < 50 and (para.endswith(':') or para.startswith('# '))
        is_heading2 = re.match(r'^\d+\.\s', para) is not None
        is_heading3 = re.match(r'^\d+\)\s', para) is not None
        
        if is_heading1:
            style = doc_rules.styles.heading1 if doc_rules.styles else None
            char_pr_id = "30"  # 기본
            para_pr_id = "1"
        elif is_heading2:
            style = doc_rules.styles.heading2 if doc_rules.styles else None
            char_pr_id = "31"
            para_pr_id = "2"
        elif is_heading3:
            style = doc_rules.styles.heading3 if doc_rules.styles else None
            char_pr_id = "32"
            para_pr_id = "3"
        else:
            style = doc_rules.font if doc_rules.font else None
            char_pr_id = "30"  # 본문 기본
            para_pr_id = "0"
        
        # 5단계: 날짜 형식 적용
        if doc_rules.date_format and doc_rules.date_format.patterns:
            # 날짜 찾아서 형식 적용
            for pattern in doc_rules.date_format.patterns:
                if pattern in text:
                    # 이미 올바른 형식인지 확인
                    break
        
        # 6단계: 숫자 포맷 적용
        formatted_para = para
        if doc_rules.number_format:
            # 천 단위 구분 추가 (4자리 이상 숫자)
            formatted_para = re.sub(r'\b(\d{4,})\b', lambda m: format_number(m.group(), doc_rules.number_format), formatted_para)
        
        # 문단 생성 - 각 문단을 독립적인 hp:p로 생성
        hwpx_para = {
            "@id": str(i),
            "@paraPrIDRef": para_pr_id,
            "@styleIDRef": "0",
            "@pageBreak": "0",
            "@columnBreak": "0",
            "@merged": "0",
            "hp:run": [
                {
                    "@charPrIDRef": char_pr_id,
                    "hp:t": formatted_para
                }
            ],
            "hp:linesegarray": {
                "hp:lineseg": {
                    "@textpos": "0",
                    "@vertpos": "0",
                    "@vertsize": "800",
                    "@textheight": "800",
                    "@baseline": "680",
                    "@spacing": "480",
                    "@horzpos": "0",
                    "@horzsize": "0",
                    "@flags": "393216"
                }
            }
        }
        hwpx_paragraphs.append(hwpx_para)
    
    # 첫 번째 문단에 hp:secPr 추가
    if hwpx_paragraphs:
        sec_pr = create_sec_pr(doc_rules)
        # secPr는 별도의 run으로 추가하되 charPrIDRef 속성 추가
        sec_pr_run = {
            "@charPrIDRef": "30",
            "hp:secPr": sec_pr["hp:secPr"]
        }
        hwpx_paragraphs[0]["hp:run"] = [sec_pr_run] + hwpx_paragraphs[0]["hp:run"]
    
    # HWPX JSON 구조 생성
    hwpx_structure = {
        "meta": {
            "odf:manifest": {
                "@xmlns:odf": "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"
            }
        },
        "settings": {},
        "docInfo": {},
        "fonts": {},
        "styles": {},
        "masterPages": {},
        "sections": [
            {
                "name": "Contents/section0.xml",
                "content": {
                    "hs:sec": {
                        "@xmlns:ha": "http://www.hancom.co.kr/hwpml/2011/app",
                        "@xmlns:hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
                        "@xmlns:hp10": "http://www.hancom.co.kr/hwpml/2016/paragraph",
                        "@xmlns:hs": "http://www.hancom.co.kr/hwpml/2011/section",
                        "@xmlns:hc": "http://www.hancom.co.kr/hwpml/2011/core",
                        "@xmlns:hh": "http://www.hancom.co.kr/hwpml/2011/head",
                        "@xmlns:hhs": "http://www.hancom.co.kr/hwpml/2011/history",
                        "@xmlns:hm": "http://www.hancom.co.kr/hwpml/2011/master-page",
                        "@xmlns:hpf": "http://www.hancom.co.kr/schema/2011/hpf",
                        "@xmlns:dc": "http://purl.org/dc/elements/1.1/",
                        "@xmlns:opf": "http://www.idpf.org/2007/opf/",
                        "@xmlns:ooxmlchart": "http://www.hancom.co.kr/hwpml/2016/ooxmlchart",
                        "@xmlns:hwpunitchar": "http://www.hancom.co.kr/hwpml/2016/HwpUnitChar",
                        "@xmlns:epub": "http://www.idpf.org/2007/ops",
                        "@xmlns:config": "urn:oasis:names:tc:opendocument:xmlns:config:1.0",
                        "hp:p": hwpx_paragraphs
                    }
                }
            }
        ]
    }
    
    return hwpx_structure


def create_sec_pr(doc_rules):
    """hp:secPr 구조 생성 (페이지 설정)"""
    layout = doc_rules.layout if doc_rules.layout else None
    
    # 여백 계산 (mm → HWPX 단위, 1mm = 283.46)
    margin_left = int((layout.margin_left if layout else 20) * 283.46)
    margin_right = int((layout.margin_right if layout else 20) * 283.46)
    margin_top = int((layout.margin_top if layout else 15) * 283.46)
    margin_bottom = int((layout.margin_bottom if layout else 15) * 283.46)
    
    sec_pr = {
        "hp:secPr": {
            "@id": "",
            "@textDirection": "HORIZONTAL",
            "@spaceColumns": "1134",
            "@tabStop": "8000",
            "@tabStopVal": "4000",
            "@tabStopUnit": "HWPUNIT",
            "@textVerticalWidthHead": "0",
            "@masterPageCnt": "0",
            "hp:grid": {
                "@lineGrid": "0",
                "@charGrid": "0",
                "@wonggojiFormat": "0"
            },
            "hp:startNum": {
                "@pageStartsOn": "BOTH",
                "@page": "0",
                "@pic": "0",
                "@tbl": "0",
                "@equation": "0"
            },
            "hp:visibility": {
                "@hideFirstHeader": "0",
                "@hideFirstFooter": "0",
                "@hideFirstMasterPage": "0",
                "@border": "SHOW_ALL",
                "@fill": "SHOW_ALL",
                "@hideFirstPageNum": "0",
                "@hideFirstEmptyLine": "0",
                "@showLineNumber": "0"
            },
            "hp:lineNumberShape": {
                "@restartType": "0",
                "@countBy": "0",
                "@distance": "0",
                "@startNumber": "0"
            },
            "hp:pagePr": {
                "@landscape": "WIDELY",
                "@width": "59528",
                "@height": "84188",
                "@gutterType": "LEFT_ONLY",
                "hp:margin": {
                    "@header": "2834",
                    "@footer": "2834",
                    "@gutter": "0",
                    "@left": str(margin_left),
                    "@right": str(margin_right),
                    "@top": str(margin_top),
                    "@bottom": str(margin_bottom)
                }
            },
            "hp:footNotePr": {
                "hp:autoNumFormat": {
                    "@type": "DIGIT",
                    "@userChar": "",
                    "@prefixChar": "",
                    "@suffixChar": ")",
                    "@supscript": "0"
                },
                "hp:noteLine": {
                    "@length": "-1",
                    "@type": "SOLID",
                    "@width": "0.1 mm",
                    "@color": "#000000"
                },
                "hp:noteSpacing": {
                    "@betweenNotes": "850",
                    "@belowLine": "567",
                    "@aboveLine": "567"
                },
                "hp:numbering": {
                    "@type": "CONTINUOUS",
                    "@newNum": "1"
                },
                "hp:placement": {
                    "@place": "EACH_COLUMN",
                    "@beneathText": "0"
                }
            },
            "hp:endNotePr": {
                "hp:autoNumFormat": {
                    "@type": "DIGIT",
                    "@userChar": "",
                    "@prefixChar": "",
                    "@suffixChar": ")",
                    "@supscript": "0"
                },
                "hp:noteLine": {
                    "@length": "-1",
                    "@type": "SOLID",
                    "@width": "0.1 mm",
                    "@color": "#000000"
                },
                "hp:noteSpacing": {
                    "@betweenNotes": "850",
                    "@belowLine": "567",
                    "@aboveLine": "567"
                },
                "hp:numbering": {
                    "@type": "CONTINUOUS",
                    "@newNum": "1"
                },
                "hp:placement": {
                    "@place": "END_OF_DOCUMENT",
                    "@beneathText": "0"
                }
            },
            "hp:pageBorderFill": {
                "@type": "BOTH",
                "@textBorder": "PAPER",
                "@headerInside": "0",
                "@footerInside": "0",
                "@fillArea": "PAPER",
                "hp:offset": {
                    "@left": "1417",
                    "@right": "1417",
                    "@top": "1417",
                    "@bottom": "1417"
                }
            }
        }
    }
    
    return sec_pr


def format_number(num_str: str, format_rule) -> str:
    """숫자에 천 단위 구분 추가"""
    num = int(num_str)
    formatted = f"{num:,}"  # 1234567 → 1,234,567
    return formatted
