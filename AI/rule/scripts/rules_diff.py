"""
규칙 차이 추출 스크립트 (F 단계)
- company_rules.json과 base 규칙을 비교하여 차이점만 추출
- company_diff.json 생성
"""
import argparse
import json
import sys
from pathlib import Path

# 프로젝트 루트를 path에 추가
sys.path.insert(0, str(Path(__file__).parent.parent))

from ..utils.rule_merger import extract_differences


def main():
    parser = argparse.ArgumentParser(
        description="회사 규칙과 base 규칙을 비교하여 차이점만 추출",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  python scripts/rules_diff.py company_rules.json base_public_v4.json output/company_diff.json
        """
    )
    
    parser.add_argument('company_rules', help='회사 규칙 JSON 파일 (company_rules.json)')
    parser.add_argument('base_rules', help='기본 규칙 JSON 파일 (base_public_v4.json)')
    parser.add_argument('output', help='출력 파일 경로 (company_diff.json)')
    
    args = parser.parse_args()
    
    company_rules_path = Path(args.company_rules)
    base_rules_path = Path(args.base_rules)
    output_path = Path(args.output)
    
    print(f"\n[규칙 차이 추출 시작]")
    print(f"   회사 규칙: {company_rules_path}")
    print(f"   기본 규칙: {base_rules_path}")
    print(f"   출력: {output_path}")
    
    # 파일 존재 확인
    if not company_rules_path.exists():
        print(f"[오류] 회사 규칙 파일을 찾을 수 없습니다: {company_rules_path}")
        sys.exit(1)
    
    if not base_rules_path.exists():
        print(f"[오류] 기본 규칙 파일을 찾을 수 없습니다: {base_rules_path}")
        sys.exit(1)
    
    # 규칙 로드
    with open(company_rules_path, 'r', encoding='utf-8') as f:
        company_rules = json.load(f)
    
    with open(base_rules_path, 'r', encoding='utf-8') as f:
        base_rules = json.load(f)
    
    # 차이점 추출
    print("\n[차이점 추출 중...]")
    differences = extract_differences(base_rules, company_rules)
    
    # 메타데이터 추가
    result = {
        "metadata": {
            "type": "company_diff",
            "description": "base 규칙과 다른 부분만 포함한 회사별 규칙",
            "company_rules": str(company_rules_path),
            "base_rules": str(base_rules_path),
        },
        **differences
    }
    
    # 출력 디렉토리 생성
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 저장
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    print(f"[완료] 차이점 추출 완료: {output_path}")
    
    # 차이점 요약 출력
    if differences:
        print(f"\n[발견된 차이점 요약:]")
        if 'typography' in differences:
            typo = differences.get('typography', {})
            if 'body' in typo:
                print(f"   - 본문 폰트: {typo['body'].get('name', 'N/A')}")
        if 'format' in differences:
            fmt = differences.get('format', {})
            if 'date' in fmt:
                print(f"   - 날짜 형식: {fmt['date'].get('primary', 'N/A')}")
        if 'numbering' in differences:
            print(f"   - 번호 체계: {len(differences.get('numbering', {}).get('levels', {}))}개 레벨")
    else:
        print(f"\n[참고] base 규칙과 차이점이 없습니다.")


if __name__ == "__main__":
    main()










