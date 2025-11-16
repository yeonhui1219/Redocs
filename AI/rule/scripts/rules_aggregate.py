"""
규칙 집계 스크립트 (C~E 단계)
- candidates_*.json 파일들을 읽어서 정규화
- 집계/통계 계산 → corpus_stats.json
- 합의 규칙 산출 → company_rules.json
"""
import argparse
import json
import sys
from pathlib import Path

# 프로젝트 루트를 path에 추가
sys.path.insert(0, str(Path(__file__).parent.parent))

from ..utils.rules_normalizer import RulesNormalizer, normalize_candidate_rules
from ..utils.rules_aggregator import RulesAggregator


def main():
    parser = argparse.ArgumentParser(
        description="여러 문서의 규칙을 집계하여 합의 규칙 산출",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  # 엄격형 (공문)
  python scripts/rules_aggregate.py input/candidates output/ --strict
  
  # 유연형 (보고서/보도자료)
  python scripts/rules_aggregate.py input/candidates output/
        """
    )
    
    parser.add_argument('--in_dir', '--candidates_dir', dest='candidates_dir', 
                       help='candidates_*.json 파일들이 있는 디렉토리')
    parser.add_argument('candidates_dir_pos', nargs='?', help='candidates_*.json 파일들이 있는 디렉토리 (위치 인자)')
    parser.add_argument('--out_stats', help='출력 corpus_stats.json 파일 경로')
    parser.add_argument('--out_rules', help='출력 company_rules.json 파일 경로')
    parser.add_argument('output_dir', nargs='?', help='출력 디렉토리 (기본값: out_stats/out_rules의 부모 디렉토리)')
    parser.add_argument('--strict', action='store_true', help='엄격형 모드 (공문, 지원도 ≥ 0.7)')
    parser.add_argument('--organization', default='ACME', help='조직명 (기본값: ACME)')
    
    args = parser.parse_args()
    
    # candidates_dir 결정 (위치 인자 또는 옵션)
    candidates_dir = Path(args.candidates_dir or args.candidates_dir_pos)
    if not candidates_dir.exists():
        print(f"[오류] Candidates 디렉토리가 존재하지 않습니다: {candidates_dir}")
        sys.exit(1)
    
    # output_dir 결정
    if args.out_stats:
        output_dir = Path(args.out_stats).parent
    elif args.out_rules:
        output_dir = Path(args.out_rules).parent
    elif args.output_dir:
        output_dir = Path(args.output_dir)
    else:
        output_dir = Path('output')
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"\n[규칙 집계 시작]")
    print(f"   입력: {candidates_dir}")
    print(f"   출력: {output_dir}")
    print(f"   모드: {'엄격형' if args.strict else '유연형'}")
    
    # 1. Candidates 로드
    aggregator = RulesAggregator(strict_mode=args.strict)
    candidates_list = aggregator.load_candidates(str(candidates_dir))
    
    if not candidates_list:
        print("[오류] Candidates 파일을 찾을 수 없습니다.")
        sys.exit(1)
    
    # 2. 정규화 (C 단계)
    print("\n[C 단계: 정규화 중...]")
    normalizer = RulesNormalizer()
    normalized_candidates = []
    
    for idx, candidate in enumerate(candidates_list):
        normalized = normalizer.normalize_rule(candidate)
        normalized_candidates.append(normalized)
        
        # 정규화된 candidates 저장 (선택사항)
        normalized_path = output_dir / f"candidates_normalized_{idx+1}.json"
        with open(normalized_path, 'w', encoding='utf-8') as f:
            json.dump(normalized, f, ensure_ascii=False, indent=2)
    
    print(f"   [완료] {len(normalized_candidates)}개 문서 정규화 완료")
    
    # 3. 집계/통계 (D 단계)
    print("\n[D 단계: 집계/통계 계산 중...]")
    aggregator.rules_by_doc = normalized_candidates
    
    corpus_stats = aggregator.generate_corpus_stats()
    
    # corpus_stats.json 저장
    corpus_stats_path = Path(args.out_stats) if args.out_stats else (output_dir / "corpus_stats.json")
    corpus_stats_path.parent.mkdir(parents=True, exist_ok=True)
    with open(corpus_stats_path, 'w', encoding='utf-8') as f:
        json.dump(corpus_stats, f, ensure_ascii=False, indent=2)
    
    print(f"   [완료] corpus_stats.json 저장: {corpus_stats_path}")
    print(f"   - 문서 수: {corpus_stats['docs']}")
    print(f"   - 폰트 분포: {len(corpus_stats.get('font_distribution', []))}개")
    
    date_formats = corpus_stats.get('date_formats', {})
    if isinstance(date_formats, dict):
        print(f"   - 날짜 형식: {date_formats.get('primary', 'N/A')} (지원도: {date_formats.get('support', 0.0):.2f})")
    
    # 4. 합의 규칙 산출 (E 단계)
    print("\n[E 단계: 합의 규칙 산출 중...]")
    company_rules = aggregator.generate_company_rules(corpus_stats)
    
    # 조직명 설정
    company_rules['context']['organization'] = args.organization
    
    # company_rules.json 저장
    company_rules_path = Path(args.out_rules) if args.out_rules else (output_dir / "company_rules.json")
    company_rules_path.parent.mkdir(parents=True, exist_ok=True)
    with open(company_rules_path, 'w', encoding='utf-8') as f:
        json.dump(company_rules, f, ensure_ascii=False, indent=2)
    
    print(f"   [완료] company_rules.json 저장: {company_rules_path}")
    print(f"   - 기본 폰트: {company_rules['typography']['body']['name']}")
    print(f"   - 날짜 형식: {company_rules['format']['date']['primary']} (대체: {len(company_rules['format']['date'].get('alternates', []))}개)")
    print(f"   - 번호 체계 레벨: {len(company_rules['numbering']['levels'])}개")
    print(f"   - 신뢰도: {company_rules['report']['confidence']:.2f}")
    print(f"   - 증거 샘플: {len(company_rules['report']['evidence_samples'])}개")
    
    print(f"\n[규칙 집계 완료!]")
    print(f"   - corpus_stats.json: {corpus_stats_path}")
    print(f"   - company_rules.json: {company_rules_path}")


if __name__ == "__main__":
    main()

