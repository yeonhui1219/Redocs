"""
요소 타입 확인: HWPX 문서에서 특정 텍스트가 이미지인지 텍스트인지 확인
"""
import json
import sys
from pathlib import Path
from typing import Dict, Any, List


def is_image_element(obj: Dict[str, Any]) -> bool:
    """이미지 요소인지 확인"""
    if not isinstance(obj, dict):
        return False
    
    # hp:picture가 있고 @binItemRef 또는 @ref가 있으면 이미지
    if 'hp:picture' in obj:
        pic = obj.get('hp:picture')
        if isinstance(pic, dict):
            if '@binItemRef' in pic or '@ref' in pic:
                return True
    
    # hp:ctrl 안에 hp:picture가 있으면 이미지
    if 'hp:ctrl' in obj:
        ctrl = obj.get('hp:ctrl')
        if isinstance(ctrl, dict):
            pic = ctrl.get('hp:picture')
            if isinstance(pic, dict):
                if '@binItemRef' in pic or '@ref' in pic:
                    return True
    
    return False


def find_text_in_hwpx(json_data: Dict[str, Any], search_text: str) -> List[Dict[str, Any]]:
    """HWPX JSON에서 텍스트 찾기"""
    results = []
    
    def search(obj, path="", depth=0):
        if depth > 20:
            return
        
        if isinstance(obj, dict):
            # 텍스트 확인
            text_content = None
            
            if 'hp:t' in obj:
                t_val = obj['hp:t']
                if isinstance(t_val, str) and search_text in t_val:
                    text_content = t_val
                elif isinstance(t_val, dict) and '#text' in t_val:
                    if search_text in str(t_val['#text']):
                        text_content = str(t_val['#text'])
            
            if '#text' in obj and search_text in str(obj['#text']):
                text_content = str(obj['#text'])
            
            if text_content:
                is_img = is_image_element(obj)
                results.append({
                    'path': path,
                    'text': text_content,
                    'is_image': is_img,
                    'has_picture': 'hp:picture' in obj or ('hp:ctrl' in obj and 'hp:picture' in obj.get('hp:ctrl', {})),
                    'has_bin_ref': False,
                })
                
                # @binItemRef 확인
                if 'hp:picture' in obj:
                    pic = obj.get('hp:picture')
                    if isinstance(pic, dict):
                        if '@binItemRef' in pic:
                            results[-1]['has_bin_ref'] = True
                            results[-1]['bin_ref'] = pic.get('@binItemRef')
                
                if 'hp:ctrl' in obj:
                    ctrl = obj.get('hp:ctrl')
                    if isinstance(ctrl, dict) and 'hp:picture' in ctrl:
                        pic = ctrl.get('hp:picture')
                        if isinstance(pic, dict) and '@binItemRef' in pic:
                            results[-1]['has_bin_ref'] = True
                            results[-1]['bin_ref'] = pic.get('@binItemRef')
            
            # 재귀 탐색
            for key, value in obj.items():
                new_path = f"{path}.{key}" if path else key
                search(value, new_path, depth + 1)
        
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                new_path = f"{path}[{idx}]" if path else f"[{idx}]"
                search(item, new_path, depth + 1)
    
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        search(content, f"sections[{sections.index(section)}].content")
    
    return results


def main():
    if len(sys.argv) < 3:
        print("사용법: python check_element_type.py <flattened_document.json 경로> <검색할 텍스트>")
        print("예시: python check_element_type.py output/lh/doc_1/flattened_document.json '보도자료'")
        sys.exit(1)
    
    json_path = Path(sys.argv[1])
    search_text = sys.argv[2]
    
    if not json_path.exists():
        print(f"파일을 찾을 수 없습니다: {json_path}")
        sys.exit(1)
    
    with open(json_path, 'r', encoding='utf-8') as f:
        json_data = json.load(f)
    
    results = find_text_in_hwpx(json_data, search_text)
    
    if not results:
        print(f"'{search_text}' 텍스트를 찾을 수 없습니다.")
        return
    
    print(f"\n'{search_text}' 검색 결과: {len(results)}개 발견\n")
    print("=" * 80)
    
    for i, result in enumerate(results, 1):
        print(f"\n[{결과 {i}]")
        print(f"  경로: {result['path']}")
        print(f"  텍스트: {result['text'][:100]}...")
        print(f"  타입: {'이미지' if result['is_image'] else '텍스트'}")
        print(f"  hp:picture 존재: {result['has_picture']}")
        print(f"  @binItemRef 존재: {result['has_bin_ref']}")
        if result.get('bin_ref'):
            print(f"  BinData 참조: {result['bin_ref']}")
    
    print("\n" + "=" * 80)
    print("\n[판별 기준]")
    print("  - 이미지: hp:picture + @binItemRef 또는 @ref 속성이 있음")
    print("  - 텍스트: hp:t 또는 #text에 텍스트가 있고, hp:picture가 없음")


if __name__ == "__main__":
    main()

