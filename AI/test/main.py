"""
HWPX 보고서 형식 자동화 시스템
- HWPX → JSON 변환 및 규칙 추출
- 텍스트 + 규칙 → HWPX 변환 (한글 Automation API 사용)
"""
import argparse
import sys
import json
from pathlib import Path

from converter.hwpx_to_json import convert_hwpx_to_json
from analyzer.rule_extractor import extract_rules
from analyzer.rules import DocumentRules
from utils.file_handler import write_json, read_json, ensure_dir


def mode_extract(hwpx_path: str, output_dir: str):
    """모드 1: HWPX에서 규칙 추출"""
    print("\n[HWPX에서 규칙 추출 중...]")
    print(f"   입력: {hwpx_path}")
    print(f"   출력: {output_dir}")
    
    # 1. HWPX → JSON 변환
    converted_data = convert_hwpx_to_json(hwpx_path, output_dir)
    json_data = converted_data.get('flattened', converted_data)  # 호환성 유지
    
    # merged 데이터도 전달
    if 'merged' in converted_data:
        json_data['_merged'] = converted_data['merged']
    
    # 2. 규칙 추출
    print("\n[서식 규칙 추출 중...]")
    rules = extract_rules(json_data)
    
    # 3. 규칙 저장
    rules_path = Path(output_dir) / "rules.json"
    write_json(rules.to_dict(), str(rules_path))
    
    print(f"\n[규칙 추출 완료!]")
    print(f"   규칙 파일: {rules_path}")
    print(f"\n[추출된 규칙:]")
    print(f"   - 폰트: {rules.font.name}, {rules.font.size}pt")
    print(f"   - 띄어쓰기: {rules.spacing.word_spacing}")
    print(f"   - 들여쓰기: {rules.indentation.first_line_indent}")
    print(f"   - 날짜 형식: {rules.date_format.format}")
    
    # 새로운 규칙 표시
    if rules.layout:
        print(f"\n[문서 레이아웃:]")
        print(f"   - 용지: {rules.layout.page_size}")
        print(f"   - 여백: {rules.layout.margin_top}mm (상/하), {rules.layout.margin_left}mm (좌/우)")
    
    if rules.number_format:
        fmt = rules.number_format
        print(f"\n[숫자 형식:]")
        if fmt.number_patterns:
            print(f"   - 숫자 패턴: {fmt.number_patterns[:3]}")
        if fmt.time_patterns:
            print(f"   - 시간 패턴: {fmt.time_patterns[:3]}")
        if fmt.currency_patterns:
            print(f"   - 통화 패턴: {fmt.currency_patterns[:3]}")
    
    if rules.replacements and rules.replacements.forbidden_words:
        found = [w for w in rules.replacements.forbidden_words if w in str(rules.replacements.replacements)]
        if found:
            print(f"\n[금칙어 발견:] {found}")


def mode_apply(text_path: str, rules_path: str, output_path: str):
    """모드 2: 텍스트에 규칙 적용하여 HWPX 생성 (json_to_hwpx.py 활용)"""
    print("\n[텍스트에 규칙 적용 중... (json_to_hwpx.py 활용)]")
    print(f"   텍스트: {text_path}")
    print(f"   규칙: {rules_path}")
    print(f"   출력: {output_path}")
    
    # 텍스트 파일 읽기
    with open(text_path, 'r', encoding='utf-8') as f:
        text_content = f.read()
    
    # 규칙 파일 읽기
    with open(rules_path, 'r', encoding='utf-8') as f:
        rules = json.load(f)
    
    # 텍스트에 규칙 적용
    print("\n[텍스트에 규칙 적용 중...]")
    from apply_rules_to_text import RuleApplier
    applier = RuleApplier(rules)
    modified_text, stats = applier.apply(text_content)
    print(f"  수정된 줄: {len(stats['changes'])}개")
    
    # 템플릿 HWPX 경로 (기본값)
    template_hwpx = 'input/sample.hwpx'
    if not Path(template_hwpx).exists():
        print(f"  ⚠️ 템플릿 파일을 찾을 수 없습니다: {template_hwpx}")
        print(f"     템플릿 파일을 준비하거나 경로를 확인해주세요.")
        return
    
    # json_to_hwpx.py 활용하여 생성
    from converter.json_based_hwpx import create_hwpx_from_text_with_json_converter
    create_hwpx_from_text_with_json_converter(
        modified_text,
        template_hwpx,
        output_path,
        rules
    )


def main():
    parser = argparse.ArgumentParser(
        description="HWPX 보고서 형식 자동화 시스템",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  # 1단계: HWPX에서 규칙 추출
  python main.py extract input.hwpx output_dir/
  
  # 2단계: 텍스트에 규칙 적용
  python main.py apply input.txt rules.json output.hwpx
        """
    )
    
    subparsers = parser.add_subparsers(dest='mode', help='작업 모드')
    
    # extract 모드
    parser_extract = subparsers.add_parser('extract', help='HWPX에서 규칙 추출')
    parser_extract.add_argument('hwpx', help='입력 HWPX 파일')
    parser_extract.add_argument('output', help='출력 디렉토리')
    
    # apply 모드
    parser_apply = subparsers.add_parser('apply', help='텍스트에 규칙 적용')
    parser_apply.add_argument('text', help='입력 텍스트 파일')
    parser_apply.add_argument('rules', help='규칙 JSON 파일')
    parser_apply.add_argument('output', help='출력 HWPX 파일')
    
    args = parser.parse_args()
    
    if args.mode == 'extract':
        mode_extract(args.hwpx, args.output)
    elif args.mode == 'apply':
        mode_apply(args.text, args.rules, args.output)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
