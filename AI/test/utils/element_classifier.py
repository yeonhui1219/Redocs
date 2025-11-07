"""
요소 분류: HWPX에서 이미지와 텍스트를 구분
"""
from typing import Dict, Any, Optional, Tuple


def is_image_element(obj: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """
    HWPX 객체가 이미지인지 판별
    
    Args:
        obj: HWPX JSON 객체
        
    Returns:
        (is_image, reason) 튜플
        - is_image: True면 이미지, False면 텍스트
        - reason: 판별 이유
    """
    if not isinstance(obj, dict):
        return False, None
    
    # 1. hp:picture가 있으면 이미지
    if 'hp:picture' in obj:
        pic = obj.get('hp:picture')
        if isinstance(pic, dict):
            # @binItemRef 또는 @ref가 있으면 이미지
            if '@binItemRef' in pic or '@ref' in pic:
                return True, "hp:picture with @binItemRef/@ref"
    
    # 2. hp:ctrl 안에 hp:picture가 있으면 이미지 (anchored control)
    if 'hp:ctrl' in obj:
        ctrl = obj.get('hp:ctrl')
        if isinstance(ctrl, dict):
            pic = ctrl.get('hp:picture')
            if isinstance(pic, dict):
                if '@binItemRef' in pic or '@ref' in pic:
                    return True, "hp:ctrl -> hp:picture with @binItemRef/@ref"
    
    # 3. 텍스트 요소 확인
    if 'hp:t' in obj or '#text' in obj:
        # hp:t나 #text가 있고, hp:picture가 없으면 텍스트
        if 'hp:picture' not in obj:
            return False, "hp:t or #text without hp:picture"
    
    return False, "unknown"


def classify_hwpx_element(obj: Dict[str, Any]) -> str:
    """
    HWPX 요소를 분류
    
    Returns:
        'image', 'text', 'line', 'box', 'table', 'unknown'
    """
    is_img, reason = is_image_element(obj)
    if is_img:
        return 'image'
    
    # 텍스트 확인
    if 'hp:t' in obj or '#text' in obj:
        return 'text'
    
    # 선 확인
    if 'hp:line' in obj:
        return 'line'
    
    # 박스 확인
    if 'hp:shape' in obj and 'hp:picture' not in obj:
        shape = obj.get('hp:shape')
        if isinstance(shape, dict):
            # 텍스트가 없는 shape는 박스일 수 있음
            if 'hp:tx' not in shape:
                return 'box'
    
    # 표 확인
    if 'hp:tbl' in obj:
        return 'table'
    
    return 'unknown'


def find_element_in_hwpx(json_data: Dict[str, Any], search_text: str) -> List[Dict[str, Any]]:
    """
    HWPX JSON에서 특정 텍스트를 가진 요소 찾기
    
    Args:
        json_data: HWPX JSON 데이터
        search_text: 찾을 텍스트
        
    Returns:
        찾은 요소들의 리스트 (타입, 위치, 내용 포함)
    """
    results = []
    
    def search_in_obj(obj, path="", depth=0):
        if depth > 20:
            return
        
        if isinstance(obj, dict):
            # 텍스트 확인
            text_found = False
            text_content = ""
            
            if 'hp:t' in obj:
                t_val = obj['hp:t']
                if isinstance(t_val, str) and search_text in t_val:
                    text_found = True
                    text_content = t_val
                elif isinstance(t_val, dict) and '#text' in t_val:
                    if search_text in str(t_val['#text']):
                        text_found = True
                        text_content = str(t_val['#text'])
            
            if '#text' in obj and search_text in str(obj['#text']):
                text_found = True
                text_content = str(obj['#text'])
            
            if text_found:
                elem_type = classify_hwpx_element(obj)
                results.append({
                    'type': elem_type,
                    'path': path,
                    'text': text_content,
                    'is_image': is_image_element(obj)[0],
                    'has_picture': 'hp:picture' in obj or ('hp:ctrl' in obj and 'hp:picture' in obj.get('hp:ctrl', {})),
                    'has_text': 'hp:t' in obj or '#text' in obj,
                })
            
            # 재귀 탐색
            for key, value in obj.items():
                new_path = f"{path}.{key}" if path else key
                search_in_obj(value, new_path, depth + 1)
        
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                new_path = f"{path}[{idx}]" if path else f"[{idx}]"
                search_in_obj(item, new_path, depth + 1)
    
    # sections에서 검색
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        search_in_obj(content, f"sections[{sections.index(section)}].content")
    
    return results

