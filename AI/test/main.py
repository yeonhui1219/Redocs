"""
문서 보고서 형식 자동화 시스템
- DOCX/HWPX → JSON 변환 및 규칙 추출
- 텍스트 + 규칙 → DOCX 생성
"""
import argparse
import sys
import json
from pathlib import Path

from converter.docx_to_json import convert_docx_to_json
from converter.hwpx_to_json import convert_hwpx_to_json
from analyzer.rule_extractor import extract_rules
from analyzer.rules import DocumentRules
from utils.file_handler import write_json, read_json, ensure_dir
from utils.rule_merger import load_and_merge_rules, extract_differences, save_custom_rules


def mode_extract(input_path: str, output_dir: str, base_rules_path: str = "base_public_v4.json"):
    """
    모드 1: DOCX/HWPX에서 규칙 추출 (base와 비교하여 차이점만 저장)
    
    Args:
        input_path: 입력 파일 경로 (DOCX 또는 HWPX)
        output_dir: 출력 디렉토리
        base_rules_path: 기본 규칙 파일 경로 (기본값: base_public_v4.json)
    """
    input_file = Path(input_path)
    file_ext = input_file.suffix.lower()
    
    # 파일 형식 확인
    if file_ext == '.docx':
        file_type = "DOCX"
    elif file_ext == '.hwpx':
        file_type = "HWPX"
    else:
        raise ValueError(f"지원하지 않는 파일 형식입니다: {file_ext}. .docx 또는 .hwpx 파일을 사용해주세요.")
    
    print(f"\n[{file_type}에서 규칙 추출 중...]")
    print(f"   입력: {input_path}")
    print(f"   출력: {output_dir}")
    print(f"   기본 규칙: {base_rules_path}")
    
    # 0. base 규칙 로드
    base_rules = {}
    if Path(base_rules_path).exists():
        with open(base_rules_path, 'r', encoding='utf-8') as f:
            base_rules = json.load(f)
        print(f"\n[기본 규칙 로드 완료] {base_rules_path}")
    else:
        print(f"\n[경고] 기본 규칙 파일을 찾을 수 없습니다: {base_rules_path}")
        print(f"     전체 규칙을 추출합니다.")
    
    # 1. 파일 형식에 따라 변환
    ensure_dir(output_dir)
    if file_ext == '.docx':
        converted_data = convert_docx_to_json(input_path, output_dir)
    else:  # .hwpx
        converted_data = convert_hwpx_to_json(input_path, output_dir)
    # 변환 함수는 {'flattened': flattened_data, 'merged': merged_data} 반환
    flattened = converted_data.get('flattened')
    
    # flattened가 데이터 객체인지 파일 경로인지 확인
    if isinstance(flattened, dict):
        # 데이터 객체인 경우 바로 사용
        json_data = flattened
    elif isinstance(flattened, str):
        # 파일 경로인 경우 (호환성을 위해)
        with open(flattened, 'r', encoding='utf-8') as f:
            json_data = json.load(f)
    else:
        # merged가 있으면 merged 사용, 없으면 converted_data 자체 사용
        merged = converted_data.get('merged')
        if merged:
            json_data = merged
        else:
            json_data = converted_data
    
    # 2. 규칙 추출
    print("\n[서식 규칙 추출 중...]")
    rules = extract_rules(json_data)
    company_rules_dict = rules.to_dict()
    
    # 3. base와 비교하여 차이점 추출
    if base_rules:
        print("\n[기본 규칙과 비교 중...]")
        differences = extract_differences(base_rules, company_rules_dict)
        
        # 4. AI 검증 (차이점이 있고 복잡한 규칙인 경우)
        from utils.rule_merger import should_validate_with_ai, ai_validate_differences
        if should_validate_with_ai(differences):
            print("\n[AI 검증 모드 활성화]")
            differences = ai_validate_differences(
                json_data, 
                differences, 
                base_rules,
                company_rules_dict
            )
        
        # 차이점만 저장
        custom_rules_path = Path(output_dir) / "custom_rules.json"
        save_custom_rules(differences, str(custom_rules_path))
        
        print(f"\n[규칙 추출 완료!]")
        print(f"   회사별 규칙 (차이점만): {custom_rules_path}")
        
        # 차이점 요약 출력
        if differences:
            print(f"\n[발견된 차이점 요약:]")
            if 'font' in differences:
                print(f"   - 폰트: {differences.get('font', {}).get('name', 'N/A')}")
            if 'layout' in differences:
                layout = differences.get('layout', {})
                if 'margin_top' in layout or 'margin_left' in layout:
                    print(f"   - 여백: {layout}")
            if 'styles' in differences:
                print(f"   - 스타일: 제목/본문 크기 등")
        else:
            print(f"\n[참고] base 규칙과 차이점이 없습니다. (회사 문서가 base 규칙을 따르고 있음)")
            print(f"     custom_rules.json 파일은 거의 비어있거나 메타데이터만 포함됩니다.")
            print(f"     사용 시: base + custom_rules = 전체 규칙이 됩니다.")
    else:
        # base 규칙이 없으면 전체 규칙 저장 (기존 방식, 호환성 유지)
        rules_path = Path(output_dir) / "rules.json"
        write_json(company_rules_dict, str(rules_path))
        print(f"\n[규칙 추출 완료!]")
        print(f"   규칙 파일: {rules_path}")
        print(f"   (참고: base_public_v4.json을 사용하면 차이점만 저장됩니다)")
    
    print(f"\n[추출된 규칙 요약:]")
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


def mode_apply(text_path: str, rules_path: str, output_path: str, base_rules_path: str = "base_public_v4.json"):
    """
    모드 2: 텍스트에 규칙 적용하여 DOCX 생성
    
    Args:
        text_path: 입력 텍스트 파일 경로
        rules_path: 회사별 규칙 JSON 파일 경로 (custom_rules.json 또는 전체 rules.json)
        output_path: 출력 DOCX 파일 경로
        base_rules_path: 기본 규칙 파일 경로 (기본값: base_public_v4.json)
    """
    print("\n[텍스트에 규칙 적용 중...]")
    print(f"   텍스트: {text_path}")
    print(f"   회사 규칙: {rules_path}")
    print(f"   기본 규칙: {base_rules_path}")
    print(f"   출력: {output_path}")
    
    # 규칙 병합: base + 회사별 규칙
    print("\n[규칙 병합 중...]")
    final_rules = load_and_merge_rules(base_rules_path, rules_path)
    
    if not final_rules:
        print(f"   ⚠️ 규칙 로드 실패. 회사 규칙 파일만 사용합니다.")
        with open(rules_path, 'r', encoding='utf-8') as f:
            final_rules = json.load(f)
    else:
        print(f"   [완료] 규칙 병합 완료 (base + 회사별 규칙)")
    
    # 병합된 규칙을 임시 파일로 저장 (json_to_docx가 파일 경로를 받음)
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(final_rules, f, ensure_ascii=False, indent=2)
        temp_rules_path = f.name
    
    try:
        # DOCX 생성
        print("\n[DOCX 생성 중...]")
        from converter.json_to_docx import json_to_docx
        json_to_docx(
            rules_path=temp_rules_path,
            text_path=text_path,
            out_path=output_path,
            use_normalizer=True
        )
        print(f"\n[완료] DOCX 파일 생성: {output_path}")
    finally:
        # 임시 파일 삭제
        Path(temp_rules_path).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(
        description="문서 보고서 형식 자동화 시스템 (DOCX/HWPX 지원)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  # 1단계: DOCX/HWPX에서 규칙 추출
  python main.py extract input.docx output_dir/
  python main.py extract input.hwpx output_dir/
  
  # 2단계: 텍스트에 규칙 적용하여 DOCX 생성
  python main.py apply input.txt output_dir/custom_rules.json output.docx
        """
    )
    
    subparsers = parser.add_subparsers(dest='mode', help='작업 모드')
    
    # extract 모드
    parser_extract = subparsers.add_parser('extract', help='DOCX/HWPX에서 규칙 추출')
    parser_extract.add_argument('input_file', help='입력 파일 (DOCX 또는 HWPX)')
    parser_extract.add_argument('output', help='출력 디렉토리')
    
    # apply 모드
    parser_apply = subparsers.add_parser('apply', help='텍스트에 규칙 적용하여 DOCX 생성')
    parser_apply.add_argument('text', help='입력 텍스트 파일')
    parser_apply.add_argument('rules', help='규칙 JSON 파일 (custom_rules.json 또는 rules.json)')
    parser_apply.add_argument('output', help='출력 DOCX 파일')
    
    args = parser.parse_args()
    
    if args.mode == 'extract':
        mode_extract(args.input_file, args.output)
    elif args.mode == 'apply':
        mode_apply(args.text, args.rules, args.output)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
