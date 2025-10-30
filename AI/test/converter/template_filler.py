"""템플릿 기반으로 텍스트를 HWPX JSON 구조에 채우기"""
import json
from typing import Dict, Any, List


def apply_formatting_with_template(text: str, template_json: Dict[str, Any]) -> Dict[str, Any]:
    """
    텍스트를 템플릿 JSON 구조에 채워서 HWPX JSON 생성
    
    Args:
        text: 입력 텍스트
        template_json: 유효한 HWPX의 JSON 구조 (템플릿)
        
    Returns:
        텍스트가 채워진 HWPX JSON 구조
    """
    # 템플릿 복사
    result_json = json.loads(json.dumps(template_json))
    
    # 텍스트를 문단으로 분리
    paragraphs = [p.strip() for p in text.split('\n') if p.strip()]
    
    if not paragraphs:
        return result_json
    
    # 템플릿의 첫 번째 섹션 찾기
    sections = result_json.get('sections', [])
    if not sections:
        return result_json
    
    section = sections[0]
    content = section.get('content', {})
    hs_sec = content.get('hs:sec', {})
    hp_p_list = hs_sec.get('hp:p', [])
    
    if not hp_p_list:
        return result_json
    
    # 템플릿의 첫 번째 hp:p 구조 (secPr 포함) 유지
    first_para_template = hp_p_list[0] if hp_p_list else {}
    
    # 새로운 hp:p 리스트 생성
    new_hp_p_list = []
    
    # 첫 번째 문단: secPr 포함하되 표와 이미지는 제거
    if first_para_template:
        new_first_para = json.loads(json.dumps(first_para_template))
        # hp:run 정리: secPr만 남기고 나머지 제거
        runs = new_first_para.get('hp:run', [])
        cleaned_runs = []
        for run in runs:
            # hp:secPr 또는 hp:t만 포함
            if 'hp:secPr' in run:
                cleaned_runs.append(run)
            elif 'hp:t' in run and run['hp:t'] is not None:
                cleaned_runs.append({'@charPrIDRef': run.get('@charPrIDRef', '30'), 'hp:t': paragraphs[0] if paragraphs else ''})
        new_first_para['hp:run'] = cleaned_runs
        new_hp_p_list.append(new_first_para)
    
    # 나머지 문단들
    for i, para_text in enumerate(paragraphs[1:], 1):
        # 템플릿의 첫 문단을 복사해서 새 문단 생성
        para_template = json.loads(json.dumps(first_para_template))
        para_template['@id'] = str(i)
        para_template['@paraPrIDRef'] = "0"
        para_template['@pageBreak'] = "0"
        para_template['@columnBreak'] = "0"
        para_template['@merged'] = "0"
        
        # hp:run과 hp:linesegarray 유지
        if 'hp:run' in para_template:
            # hp:secPr 제거하고 hp:t만
            para_template['hp:run'] = [
                {
                    "@charPrIDRef": "30",
                    "hp:t": para_text
                }
            ]
        
        new_hp_p_list.append(para_template)
    
    # hp:p 리스트 교체
    hs_sec['hp:p'] = new_hp_p_list
    content['hs:sec'] = hs_sec
    section['content'] = content
    sections[0] = section
    result_json['sections'] = sections
    
    return result_json

