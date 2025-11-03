"""규칙 병합 및 차이점 추출 유틸리티"""
import json
from typing import Dict, Any, Optional
from pathlib import Path


def deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    """
    두 딕셔너리를 재귀적으로 병합 (overlay가 base를 덮어씀)
    
    Args:
        base: 기본 규칙 딕셔너리
        overlay: 덮어쓸 규칙 딕셔너리
        
    Returns:
        병합된 규칙 딕셔너리
    """
    result = base.copy()
    
    for key, value in overlay.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            # 둘 다 딕셔너리면 재귀 병합
            result[key] = deep_merge(result[key], value)
        else:
            # 그 외의 경우 overlay로 덮어쓰기
            result[key] = value
    
    return result


def extract_differences(base: Dict[str, Any], company: Dict[str, Any]) -> Dict[str, Any]:
    """
    base와 company 규칙을 비교하여 차이점만 추출
    
    Args:
        base: 기본 규칙 딕셔너리
        company: 회사 규칙 딕셔너리
        
    Returns:
        base와 다른 부분만 포함한 딕셔너리 (차이점만)
    """
    differences = {}
    
    for key, company_value in company.items():
        if key not in base:
            # base에 없는 키는 그대로 추가
            differences[key] = company_value
        elif isinstance(base[key], dict) and isinstance(company_value, dict):
            # 둘 다 딕셔너리면 재귀적으로 비교
            sub_diff = extract_differences(base[key], company_value)
            if sub_diff:  # 차이점이 있으면
                differences[key] = sub_diff
        elif base[key] != company_value:
            # 값이 다르면 차이점으로 추가
            differences[key] = company_value
    
    return differences


def load_and_merge_rules(base_path: str, company_path: Optional[str] = None) -> Dict[str, Any]:
    """
    base 규칙과 회사별 규칙을 로드하여 병합
    
    Args:
        base_path: base 규칙 JSON 파일 경로
        company_path: 회사별 규칙 JSON 파일 경로 (선택사항)
        
    Returns:
        병합된 규칙 딕셔너리
    """
    # 1. base 규칙 로드
    with open(base_path, 'r', encoding='utf-8') as f:
        base_rules = json.load(f)
    
    # 2. 회사별 규칙 로드 (있으면)
    if company_path and Path(company_path).exists():
        with open(company_path, 'r', encoding='utf-8') as f:
            company_rules = json.load(f)
        # 병합 (company가 base 덮어쓰기)
        return deep_merge(base_rules, company_rules)
    else:
        # 회사별 규칙이 없으면 base만 반환
        return base_rules


def save_custom_rules(differences: Dict[str, Any], output_path: str):
    """
    차이점만 포함한 회사별 규칙 파일 저장
    
    Args:
        differences: 차이점 딕셔너리
        output_path: 저장할 파일 경로
    """
    # 메타데이터 추가
    result = {
        "metadata": {
            "type": "company_custom_rules",
            "description": "base_public_v4.json과 다른 부분만 포함한 회사별 규칙"
        },
        **differences
    }
    
    # 파일 저장
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    return result

