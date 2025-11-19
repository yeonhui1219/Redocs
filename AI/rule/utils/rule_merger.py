"""규칙 병합 및 차이점 추출 유틸리티"""
import json
from typing import Dict, Any, Optional
from pathlib import Path
from ..config import AI_RULE_EXTRACTION


def deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    """
    두 딕셔너리를 재귀적으로 병합 (overlay가 base를 덮어씀)
    base의 모든 키를 유지하고, overlay의 키로 덮어쓰기
    
    Args:
        base: 기본 규칙 딕셔너리 (모든 키 포함)
        overlay: 덮어쓸 규칙 딕셔너리 (차이점만)
        
    Returns:
        병합된 규칙 딕셔너리 (base 전체 + overlay로 덮어쓴 값)
    """
    import copy
    # base를 깊은 복사하여 시작 (모든 중첩 구조 보존)
    result = copy.deepcopy(base)
    
    for key, value in overlay.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            # 둘 다 딕셔너리면 재귀 병합
            result[key] = deep_merge(result[key], value)
        else:
            # 그 외의 경우 overlay로 덮어쓰기
            # overlay에 있는 키는 base를 덮어씀
            result[key] = copy.deepcopy(value) if isinstance(value, dict) else value
    
    return result


def are_values_equivalent(value1: Any, value2: Any) -> bool:
    """
    값 동치 비교 (정규화 후 비교)
    예) 날짜 포맷 변형은 동일로 취급
    """
    # None 또는 기본값 스킵
    if value1 is None or value2 is None:
        return value1 == value2
    
    # 문자열 비교 (정규화된 날짜 형식 등)
    if isinstance(value1, str) and isinstance(value2, str):
        # 공백 정규화
        v1_norm = ' '.join(value1.split())
        v2_norm = ' '.join(value2.split())
        if v1_norm == v2_norm:
            return True
    
    # 딕셔너리 비교 (날짜 형식의 primary 등)
    if isinstance(value1, dict) and isinstance(value2, dict):
        # date 형식의 primary 비교
        if 'primary' in value1 and 'primary' in value2:
            v1_primary = value1['primary'].strip()
            v2_primary = value2['primary'].strip()
            # 기본 비교
            if v1_primary == v2_primary:
                return True
            # 정규화 후 비교 (간단한 변형 허용)
            v1_norm = ' '.join(v1_primary.split())
            v2_norm = ' '.join(v2_primary.split())
            if v1_norm == v2_norm:
                return True
    
    return False


def extract_differences(base: Dict[str, Any], company: Dict[str, Any]) -> Dict[str, Any]:
    """
    base와 company 규칙을 비교하여 차이점만 추출
    동치 비교 및 confidence 기반 필터링 포함
    
    Args:
        base: 기본 규칙 딕셔너리
        company: 회사 규칙 딕셔너리
        
    Returns:
        base와 다른 부분만 포함한 딕셔너리 (차이점만)
    """
    differences = {}
    confidence_threshold = 0.5  # confidence < 0.5인 항목은 review_needed 표시
    
    for key, company_value in company.items():
        # 메타데이터는 제외
        if key == 'metadata':
            continue
        
        # numbering은 공문서 표준이므로 차이점 추출에서 제외
        # (base 규칙의 numbering을 그대로 사용)
        if key == 'numbering':
            continue
        
        # report.confidence 낮은 항목은 review_needed 표시
        if key == 'report' and isinstance(company_value, dict):
            confidence = company_value.get('confidence', 1.0)
            if confidence < confidence_threshold:
                company_value['review_needed'] = True
        
        # 특수 처리: typography 규칙 비교
        if key == 'typography' and isinstance(company_value, dict):
            base_typography = base.get('typography', {})
            if isinstance(base_typography, dict):
                company_body = company_value.get('body', {})
                base_body = base_typography.get('body', {})
                
                if isinstance(company_body, dict) and isinstance(base_body, dict):
                    company_font = company_body.get('name')
                    base_font = base_body.get('font') or base_body.get('name')
                    
                    # 폰트 이름이 같으면 차이점에서 제외
                    if base_font and company_font and base_font == company_font:
                        continue
        
        # 특수 처리: format.date (primary 비교)
        if key == 'format' and isinstance(company_value, dict):
            company_date = company_value.get('date', {})
            base_date = base.get('format', {}).get('date', {})
            
            if isinstance(company_date, dict) and isinstance(base_date, dict):
                # primary 동치 비교
                if are_values_equivalent(company_date.get('primary'), base_date.get('primary')):
                    # primary가 같으면 date 전체 제외
                    continue
        
        if key not in base:
            # base에 없는 키는 그대로 추가
            differences[key] = company_value
        elif isinstance(base[key], dict) and isinstance(company_value, dict):
            # 둘 다 딕셔너리면 재귀적으로 비교
            sub_diff = extract_differences(base[key], company_value)
            if sub_diff:  # 차이점이 있으면
                differences[key] = sub_diff
        elif not are_values_equivalent(base[key], company_value):
            # 값이 다르면 차이점으로 추가 (동치 비교)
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


def should_validate_with_ai(differences: Dict[str, Any]) -> bool:
    """
    차이점을 AI로 검증해야 하는지 판단
    
    Args:
        differences: 추출된 차이점 딕셔너리
        
    Returns:
        AI 검증 필요 여부
    """
    # AI 사용이 비활성화되어 있으면 False
    if not AI_RULE_EXTRACTION.get("enabled", False):
        return False
    
    # API 키가 없으면 False
    if not AI_RULE_EXTRACTION.get("api_key"):
        return False
    
    # 차이점이 없으면 False
    if not differences:
        return False
    
    # 차이점이 metadata만 있으면 False
    if len(differences) == 1 and "metadata" in differences:
        return False
    
    # 검증 대상 규칙이 차이점에 포함되어 있는지 확인
    validate_rules = AI_RULE_EXTRACTION.get("validate_rules", {})
    
    # styles나 replacements가 차이점에 있으면 검증 필요
    if validate_rules.get("styles", False) and "styles" in differences:
        return True
    if validate_rules.get("replacements", False) and "replacements" in differences:
        return True
    
    return False


def ai_validate_differences(json_data: Dict[str, Any], 
                           differences: Dict[str, Any],
                           base_rules: Dict[str, Any],
                           code_rules_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    AI로 차이점 검증 및 보완
    
    Args:
        json_data: 문서 JSON 데이터
        differences: 코드로 추출한 차이점
        base_rules: 기본 규칙
        code_rules_dict: 코드로 추출한 전체 규칙 (참고용)
        
    Returns:
        AI 검증된 차이점 딕셔너리
    """
    try:
        from analyzer.ai_rule_extractor import AIRuleExtractor
        
        # AI 추출기 생성
        ai_extractor = AIRuleExtractor(
            api_key=AI_RULE_EXTRACTION["api_key"],
            base_url=AI_RULE_EXTRACTION["base_url"],
            model=AI_RULE_EXTRACTION["model"]
        )
        
        validated_differences = differences.copy()
        
        # 스타일 규칙 검증
        if "styles" in differences and AI_RULE_EXTRACTION["validate_rules"].get("styles", False):
            print("\n[AI로 스타일 규칙 검증 중...]")
            from analyzer.rules import DocumentRules, StyleRule
            
            # 코드 결과에서 스타일 규칙 추출
            code_rules = DocumentRules.from_dict(code_rules_dict)
            
            # code_rules.styles가 딕셔너리인 경우 StyleRule 객체로 변환
            if isinstance(code_rules.styles, dict):
                code_style_rule = StyleRule(**code_rules.styles) if code_rules.styles else StyleRule()
            else:
                code_style_rule = code_rules.styles if code_rules.styles else StyleRule()
            
            # AI 검증
            ai_style_rule = ai_extractor.validate_style_rule(
                json_data, 
                code_style_rule, 
                base_rules
            )
            
            # AI 결과를 딕셔너리로 변환하고 base와 비교하여 차이점만 추출
            ai_style_dict = {}
            
            if ai_style_rule.heading1:
                ai_style_dict["heading1"] = {
                    "font_size": ai_style_rule.heading1.font_size,
                    "bold": ai_style_rule.heading1.bold,
                    "align": ai_style_rule.heading1.align,
                    "page_break": ai_style_rule.heading1.page_break
                }
            if ai_style_rule.heading2:
                ai_style_dict["heading2"] = {
                    "font_size": ai_style_rule.heading2.font_size,
                    "bold": ai_style_rule.heading2.bold,
                    "align": ai_style_rule.heading2.align,
                    "page_break": ai_style_rule.heading2.page_break
                }
            if ai_style_rule.heading3:
                ai_style_dict["heading3"] = {
                    "font_size": ai_style_rule.heading3.font_size,
                    "bold": ai_style_rule.heading3.bold,
                    "align": ai_style_rule.heading3.align,
                    "page_break": ai_style_rule.heading3.page_break
                }
            
            if ai_style_rule.heading_number_style:
                ai_style_dict["heading_number_style"] = ai_style_rule.heading_number_style
            
            if ai_style_rule.body_text:
                ai_style_dict["body_text"] = {
                    "font_name": ai_style_rule.body_text.name,
                    "font_size": ai_style_rule.body_text.size,
                    "bold": ai_style_rule.body_text.bold
                }
            
            # base와 비교하여 차이점만 추출
            base_style = base_rules.get("styles", {})
            style_differences = extract_differences(base_style, ai_style_dict)
            
            if style_differences:
                validated_differences["styles"] = style_differences
                print("   [AI 검증 완료] 스타일 규칙 보완됨")
            else:
                # AI 검증 결과가 base와 같으면 차이점에서 제거
                validated_differences.pop("styles", None)
                print("   [AI 검증 완료] 스타일 규칙이 base와 동일함")
        
        # 치환 규칙 검증
        if "replacements" in differences and AI_RULE_EXTRACTION["validate_rules"].get("replacements", False):
            print("\n[AI로 치환 규칙 검증 중...]")
            from analyzer.rules import DocumentRules
            
            # 코드 결과에서 치환 규칙 추출
            code_rules = DocumentRules.from_dict(code_rules_dict)
            
            # AI 검증
            ai_replacement_rule = ai_extractor.validate_replacement_rule(
                json_data,
                code_rules.replacements,
                base_rules
            )
            
            # AI 결과를 딕셔너리로 변환
            ai_replacement_dict = {
                "replacements": ai_replacement_rule.replacements,
                "forbidden_words": ai_replacement_rule.forbidden_words,
                "recommended_words": ai_replacement_rule.recommended_words
            }
            
            # base와 비교하여 차이점만 추출
            base_replacement = base_rules.get("replacements", {})
            replacement_differences = extract_differences(base_replacement, ai_replacement_dict)
            
            if replacement_differences:
                validated_differences["replacements"] = replacement_differences
                print("   [AI 검증 완료] 치환 규칙 보완됨")
            else:
                validated_differences.pop("replacements", None)
                print("   [AI 검증 완료] 치환 규칙이 base와 동일함")
        
        return validated_differences
        
    except Exception as e:
        print(f"   [AI 검증 오류] 코드 결과 사용: {e}")
        return differences  # 폴백: 원본 차이점 반환


