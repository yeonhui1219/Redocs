"""
json_to_hwpx.py를 활용한 HWPX 생성
- 템플릿 HWPX → JSON 변환
- JSON에서 section0.xml만 수정
- JSON → HWPX 변환
"""
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from converter.json_to_hwpx import HWPXConverter


def create_enhanced_section(text: str, fonts: dict) -> str:
    """폰트 규칙을 적용한 section0.xml 생성"""
    
    # 폰트 설정
    heading_font_size = fonts.get('heading1', {}).get('size', 14)
    body_font_size = fonts.get('body', {}).get('size', 10)
    heading_bold = fonts.get('heading1', {}).get('bold', False)
    
    # section0.xml 기본 구조
    root = ET.Element('hs:sec', {
        'xmlns:hs': 'http://www.hancom.co.kr/hwpml/2011/section',
        'xmlns:hp': 'http://www.hancom.co.kr/hwpml/2011/paragraph'
    })
    
    # 섹션 속성
    sec_pr_para = ET.SubElement(root, 'hp:p')
    sec_pr = ET.SubElement(sec_pr_para, 'hp:secPr')
    
    page_pr = ET.SubElement(sec_pr, 'hp:pagePr', {
        'width': '595280',
        'height': '841880'
    })
    
    ET.SubElement(page_pr, 'hp:margin', {
        'left': '20000',
        'right': '20000', 
        'top': '15000',
        'bottom': '15000'
    })
    
    # 텍스트를 문단으로 변환
    lines = text.split('\n')
    
    for i, line in enumerate(lines):
        if line.strip():
            para = ET.SubElement(root, 'hp:p', {
                'paraPrIDRef': '100',
                'styleIDRef': '0'
            })
            
            run = ET.SubElement(para, 'hp:run')
            
            # 제목/본문 판단 (구조적 판단)
            is_heading = False
            
            # 1. 보고서 제목 (첫 번째 줄)
            if i == 0 and ('보고서' in line or '프로젝트' in line):
                is_heading = True
            
            # 2. 섹션 제목 (숫자로 시작)
            elif re.match(r'^\d+\s', line.strip()):
                is_heading = True
            
            # 3. 키워드 기반 제목
            elif any(keyword in line for keyword in ['개요', '진행현황', '성과', '향후 계획', '결론']):
                is_heading = True
            
            # 4. 부제목 (하이픈으로 시작)
            elif line.strip().startswith('-') and line.strip().endswith('-'):
                is_heading = True
            
            if is_heading:
                # 제목: 큰 폰트
                run.set('charPrIDRef', '101')  # 큰 폰트 ID
                if heading_bold:
                    run.set('bold', '1')
            else:
                # 본문: 작은 폰트
                run.set('charPrIDRef', '100')  # 작은 폰트 ID
            
            ET.SubElement(run, 'hp:t').text = line
        else:
            # 빈 줄
            para = ET.SubElement(root, 'hp:p', {
                'paraPrIDRef': '100',
                'styleIDRef': '0'
            })
            run = ET.SubElement(para, 'hp:run', {'charPrIDRef': '100'})
            ET.SubElement(run, 'hp:t')
    
    # XML 문자열로 변환
    ET.indent(root, space='  ')
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(root, encoding='unicode')


def create_hwpx_from_text_with_json_converter(
    text: str, 
    template_hwpx: str, 
    output_hwpx: str, 
    rules: dict = None
):
    """
    json_to_hwpx.py를 활용하여 텍스트를 HWPX로 변환
    
    Args:
        text: 입력 텍스트
        template_hwpx: 템플릿 HWPX 파일 경로
        output_hwpx: 출력 HWPX 파일 경로
        rules: 규칙 데이터 (선택사항)
    """
    print(f"\n{'='*60}")
    print(f"[JSON 변환기 활용 HWPX 생성]")
    print(f"{'='*60}")
    print(f"  템플릿: {template_hwpx}")
    print(f"  출력: {output_hwpx}")
    
    converter = HWPXConverter()
    
    # 1단계: 템플릿 HWPX를 JSON으로 변환
    print(f"\n[1단계] 템플릿 HWPX → JSON 변환...")
    temp_json = str(Path(output_hwpx).parent / "temp_template.json")
    converter.hwpx_to_json(template_hwpx, temp_json)
    
    # 2단계: JSON 읽기
    print(f"\n[2단계] JSON 구조 수정...")
    with open(temp_json, 'r', encoding='utf-8') as f:
        hwpx_json = json.load(f)
    
    # 3단계: section0.xml만 수정
    section0_key = 'Contents/section0.xml'
    if section0_key in hwpx_json.get('files', {}):
        # 폰트 규칙 추출
        fonts = {}
        if rules:
            if 'fonts' in rules:
                fonts = rules['fonts']
            elif 'applied_rules' in rules and 'fonts' in rules['applied_rules']:
                fonts = rules['applied_rules']['fonts']
        
        # 새로운 section0.xml 생성
        section_xml = create_enhanced_section(text, fonts)
        
        # XML을 파싱하여 JSON 구조로 변환
        try:
            import xmltodict
            section_dict = xmltodict.parse(section_xml)
            hwpx_json['files'][section0_key]['content'] = section_dict
            hwpx_json['files'][section0_key]['type'] = 'xml'
            print(f"  ✅ section0.xml 수정 완료")
        except Exception as e:
            print(f"  ⚠️ XML 파싱 실패, 텍스트로 저장: {e}")
            hwpx_json['files'][section0_key]['type'] = 'text'
            hwpx_json['files'][section0_key]['content'] = section_xml
    else:
        print(f"  ⚠️ {section0_key}를 찾을 수 없습니다.")
    
    # 4단계: 수정된 JSON을 임시 파일로 저장
    temp_modified_json = str(Path(output_hwpx).parent / "temp_modified.json")
    with open(temp_modified_json, 'w', encoding='utf-8') as f:
        json.dump(hwpx_json, f, ensure_ascii=False, indent=2)
    
    # 5단계: JSON을 HWPX로 변환
    print(f"\n[3단계] JSON → HWPX 변환...")
    converter.json_to_hwpx(temp_modified_json, output_hwpx)
    
    # 임시 파일 정리
    try:
        Path(temp_json).unlink()
        Path(temp_modified_json).unlink()
        print(f"  ✅ 임시 파일 정리 완료")
    except:
        pass
    
    print(f"\n{'='*60}")
    print(f"✅ 완료: {output_hwpx}")
    print(f"{'='*60}")


def create_hwpx_from_applied_result_with_json_converter(
    result_json_path: str,
    output_hwpx_path: str,
    template_hwpx_path: str = None
):
    """
    applied_rules_result.json을 json_to_hwpx.py로 HWPX 변환
    
    Args:
        result_json_path: applied_rules_result.json 파일 경로
        output_hwpx_path: 출력 HWPX 파일 경로
        template_hwpx_path: 템플릿 HWPX 파일 경로 (기본값: input/sample.hwpx)
    """
    if template_hwpx_path is None:
        template_hwpx_path = 'input/sample.hwpx'
    
    # 결과 JSON 읽기
    with open(result_json_path, 'r', encoding='utf-8') as f:
        result = json.load(f)
    
    modified_text = result.get('modified_text', '')
    
    # json_to_hwpx.py 활용하여 변환
    create_hwpx_from_text_with_json_converter(
        modified_text,
        template_hwpx_path,
        output_hwpx_path,
        result
    )

