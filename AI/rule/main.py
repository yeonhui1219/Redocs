"""
문서 보고서 형식 자동화 시스템
- DOCX/HWPX → JSON 변환 및 규칙 추출
"""
import argparse
import sys

from .pipeline.pipeline_runner import mode_pipeline


def main():
    parser = argparse.ArgumentParser(
        description="문서 보고서 형식 자동화 시스템 (DOCX/HWPX 지원)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  # 전체 파이프라인 실행 (B~H 단계)
  python main.py pipeline input/ output/ --company 삼성전자
  python main.py pipeline input/ output/ --company 삼성전자 --strict  # 엄격형 모드
  
  # 단일 파일도 처리 가능 (파일이 있는 디렉토리 지정)
  mkdir single_file_dir
  cp input.docx single_file_dir/
  python main.py pipeline single_file_dir/ output/ --company 삼성전자
        """
    )
    
    subparsers = parser.add_subparsers(dest='mode', help='작업 모드')
    
    # pipeline 모드 (통합 파이프라인)
    parser_pipeline = subparsers.add_parser('pipeline', help='전체 파이프라인 실행 (B~H 단계)')
    parser_pipeline.add_argument('input_dir', help='입력 디렉토리 (DOCX/HWPX 파일들, 단일 파일도 가능)')
    parser_pipeline.add_argument('output', help='출력 디렉토리')
    parser_pipeline.add_argument('base_rules', nargs='?', default='base_public_v5.json', help='기본 규칙 파일 경로')
    parser_pipeline.add_argument('--company', '-c', dest='company_name', help='회사 이름 (폴더명으로 사용)')
    parser_pipeline.add_argument('--strict', action='store_true', help='엄격형 모드 (공문, 지원도 ≥ 0.7)')
    
    args = parser.parse_args()
    
    if args.mode == 'pipeline':
        # pipeline 모드 인자 처리
        base_rules = getattr(args, 'base_rules', 'base_public_v5.json')
        company_name = getattr(args, 'company_name', None)
        strict_mode = getattr(args, 'strict', False)
        mode_pipeline(
            args.input_dir, 
            args.output, 
            base_rules, 
            company_name, 
            strict_mode
        )
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
