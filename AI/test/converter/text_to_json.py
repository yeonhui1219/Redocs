"""
텍스트를 구조화된 JSON으로 변환하는 오케스트레이터
- text_normalizer: 1차 정규화 (규칙 비의존)
- rule_applier: 2차 규칙 적용 (base_public_v5.json)
- structure_parser: 구조화 (JSON 변환)
"""
import json
from pathlib import Path
from typing import Dict, Any
from converter.text_normalizer import TextNormalizer
from converter.rule_applier import RuleApplier
from converter.structure_parser import structure_to_json


def text_to_json(
    input_txt_path: str,
    base_rules_path: str,
    output_json_path: str,
    debug: bool = False
) -> Dict[str, Any]:
    """
    텍스트를 구조화된 JSON으로 변환
    
    Args:
        input_txt_path: 입력 텍스트 파일 경로
        base_rules_path: base_public_v5.json 파일 경로
        output_json_path: 출력 JSON 파일 경로
        debug: 디버그 모드 (중간 결과 저장)
    
    Returns:
        구조화된 JSON 딕셔너리
    """
    # 1. 텍스트 읽기
    with open(input_txt_path, 'r', encoding='utf-8') as f:
        raw = f.read()
    
    if debug:
        save_debug("01_raw.txt", raw, Path(output_json_path).parent)
    
    # 2. 1차 정규화 (기본 정규화)
    normalizer = TextNormalizer()
    normalized = normalizer.normalize(raw)
    
    if debug:
        save_debug("02_normalized.txt", normalized, Path(output_json_path).parent)
    
    # 3. 2차 규칙 적용 (base_public_v5.json)
    applier = RuleApplier(base_rules_path)
    applied = applier.apply_all(normalized)
    annotations = applier.annotate(normalized)  # 구조화 힌트
    
    if debug:
        save_debug("03_applied.txt", applied, Path(output_json_path).parent)
        save_debug("04_annotations.json", json.dumps(annotations, ensure_ascii=False, indent=2), 
                  Path(output_json_path).parent, is_json=True)
    
    # 4. 구조화 (JSON 변환)
    structured = structure_to_json(applied, annotations)
    
    # 5. JSON 저장
    output_path = Path(output_json_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(structured, f, ensure_ascii=False, indent=2)
    
    return structured


def save_debug(filename: str, content: str, debug_dir: Path, is_json: bool = False):
    """디버그 모드에서 중간 결과 저장"""
    debug_dir.mkdir(parents=True, exist_ok=True)
    debug_file = debug_dir / filename
    
    if is_json:
        with open(debug_file, 'w', encoding='utf-8') as f:
            f.write(content)
    else:
        with open(debug_file, 'w', encoding='utf-8') as f:
            f.write(content)
    
    print(f"[DEBUG] 중간 결과 저장: {debug_file}")


def main():
    """CLI 진입점"""
    import sys
    
    if len(sys.argv) < 4:
        print("사용: python -m converter.text_to_json <input.txt> <base_rules.json> <output.json> [--debug]")
        sys.exit(1)
    
    input_txt_path = sys.argv[1]
    base_rules_path = sys.argv[2]
    output_json_path = sys.argv[3]
    debug = '--debug' in sys.argv
    
    try:
        result = text_to_json(input_txt_path, base_rules_path, output_json_path, debug=debug)
        print(f"✅ JSON 파일 생성: {output_json_path}")
        print(f"   - 메타 정보: {len(result.get('meta', {}))}개")
        print(f"   - 본문 항목: {len(result.get('body', []))}개")
        print(f"   - 붙임: {len(result.get('attachments', []))}개")
    except Exception as e:
        print(f"❌ 오류: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

