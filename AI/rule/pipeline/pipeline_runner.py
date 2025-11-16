"""
전체 파이프라인 실행 (B~H 단계)
- B 단계: 문서별 규칙 추출
- C~E 단계: 정규화 → 집계 → 합의 규칙 산출
- F 단계: base 규칙과 차이점 추출 (AI 검증 포함)
- G 단계: LLM용 형식으로 변환
- H 단계: 템플릿 추출 및 고정
"""
import json
from pathlib import Path
from typing import Optional
from datetime import datetime
from collections import Counter

from .batch_processor import mode_batch
from ..utils.rule_merger import extract_differences, should_validate_with_ai, ai_validate_differences
from ..utils.rules_normalizer import RulesNormalizer
from ..utils.rules_aggregator import RulesAggregator
from ..utils.template_aggregator import TemplateAggregator
from ..utils.template_freezer import TemplateFreezer
from ..utils.rule_formatter import convert_rules_to_llm_format, add_template_to_review_json
from ..config import AI_RULE_EXTRACTION


def mode_pipeline(input_dir: str, output_dir: str, base_rules_path: str = "base_public_v5.json", 
                  company_name: str = None, strict_mode: bool = False, report_format: str = None, job_id: str = None):
    """
    전체 파이프라인 실행 (B~H 단계)
    - B 단계: 문서별 규칙 추출 (candidates_*.json)
    - C 단계: 정규화
    - D 단계: 집계/통계 (corpus_stats.json)
    - E 단계: 합의 규칙 산출 (company_rules.json)
    - F 단계: base + 차이점 병합 (merged_rules.json)
    - G 단계: LLM용 형식으로 변환
    - H 단계: 템플릿 추출 및 고정
    
    Args:
        input_dir: 입력 디렉토리 (DOCX/HWPX 파일들)
        output_dir: 출력 디렉토리
        base_rules_path: 기본 규칙 파일 경로
        company_name: 회사 이름 (폴더명으로 사용)
        strict_mode: True면 엄격형(공문), False면 유연형(보고서/보도자료)
        report_format: 보고서 형식 (출력 경로에 사용)
        job_id: 작업 ID (출력 경로에 포함, 선택사항)
    """
    print(f"\n{'='*60}")
    print(f"[전체 파이프라인 시작]")
    print(f"{'='*60}")
    print(f"   입력: {input_dir}")
    print(f"   출력: {output_dir}")
    print(f"   회사: {company_name or '자동 결정'}")
    print(f"   모드: {'엄격형' if strict_mode else '유연형'}")
    
    # ============================================
    # B 단계: 문서별 규칙 추출
    # ============================================
    print(f"\n[1/5] B 단계: 문서별 규칙 추출 중...")
    candidates_dir, company_dir = mode_batch(input_dir, output_dir, base_rules_path, company_name)
    
    if not candidates_dir or not candidates_dir.exists():
        print(f"[오류] Candidates 디렉토리를 생성할 수 없습니다.")
        return
    
    # candidates 파일 확인
    candidate_files = list(candidates_dir.glob("candidates_*.json"))
    if not candidate_files:
        print(f"[오류] Candidates 파일을 찾을 수 없습니다.")
        return
    
    print(f"   [완료] {len(candidate_files)}개 문서 처리 완료")
    
    # ============================================
    # C~E 단계: 정규화 → 집계 → 합의 규칙 산출
    # ============================================
    print(f"\n[2/5] C~E 단계: 규칙 정규화 및 집계 중...")
    
    # 1. Candidates 로드
    aggregator = RulesAggregator(strict_mode=strict_mode)
    candidates_list = aggregator.load_candidates(str(candidates_dir))
    
    if not candidates_list:
        print("[오류] Candidates 파일을 로드할 수 없습니다.")
        return
    
    # 2. 정규화 (C 단계)
    print("   [C 단계: 정규화 중...]")
    normalizer = RulesNormalizer()
    normalized_candidates = []
    
    for idx, candidate in enumerate(candidates_list):
        normalized = normalizer.normalize_rule(candidate)
        normalized_candidates.append(normalized)
    
    print(f"   [완료] {len(normalized_candidates)}개 문서 정규화 완료")
    
    # 3. 집계/통계 (D 단계)
    print("   [D 단계: 집계/통계 계산 중...]")
    aggregator.rules_by_doc = normalized_candidates
    
    corpus_stats = aggregator.generate_corpus_stats()
    
    # corpus_stats는 메모리에서만 사용 (파일로 저장하지 않음)
    print(f"   [완료] 통계 계산 완료")
    print(f"   - 문서 수: {corpus_stats['docs']}")
    
    # 4. 합의 규칙 산출 (E 단계)
    print("   [E 단계: 합의 규칙 산출 중...]")
    company_rules = aggregator.generate_company_rules(corpus_stats)
    
    # 조직명 설정
    if company_name:
        company_rules['context']['organization'] = company_name
    
    # styles 정보를 candidates에서 집계하여 추가 (AI 검증을 위해 필요)
    # 주의: normalized_candidates에는 styles가 없으므로 정규화 전 candidates_list에서 가져옴
    styles_list = []
    for candidate in candidates_list:  # 정규화 전 원본 사용
        if 'styles' in candidate and candidate['styles']:
            styles_list.append(candidate['styles'])
    
    print(f"   [디버깅] styles 후보 수: {len(styles_list)}개 (전체 candidates: {len(candidates_list)}개)")
    if styles_list:
        print(f"   [디버깅] styles 정보 발견됨, 집계 시작...")
        # styles 집계: 가장 많이 사용된 제목 크기 선택
        heading1_sizes = []
        heading2_sizes = []
        heading3_sizes = []
        heading_number_styles = []
        
        for style in styles_list:
            if isinstance(style, dict):
                if 'heading1' in style and style['heading1']:
                    h1 = style['heading1']
                    if isinstance(h1, dict) and 'font_size' in h1:
                        heading1_sizes.append(h1['font_size'])
                if 'heading2' in style and style['heading2']:
                    h2 = style['heading2']
                    if isinstance(h2, dict) and 'font_size' in h2:
                        heading2_sizes.append(h2['font_size'])
                if 'heading3' in style and style['heading3']:
                    h3 = style['heading3']
                    if isinstance(h3, dict) and 'font_size' in h3:
                        heading3_sizes.append(h3['font_size'])
                if 'heading_number_style' in style:
                    heading_number_styles.append(style['heading_number_style'])
        
        # 가장 많이 사용된 값 선택
        if heading1_sizes:
            heading1_size = Counter(heading1_sizes).most_common(1)[0][0]
        else:
            heading1_size = 16
        
        if heading2_sizes:
            heading2_size = Counter(heading2_sizes).most_common(1)[0][0]
        else:
            heading2_size = 13
        
        if heading3_sizes:
            heading3_size = Counter(heading3_sizes).most_common(1)[0][0]
        else:
            heading3_size = 11
        
        if heading_number_styles:
            heading_number_style = Counter(heading_number_styles).most_common(1)[0][0]
        else:
            heading_number_style = 'dot'
        
        # company_rules에 styles 추가
        company_rules['styles'] = {
            'heading1': {
                'font_size': heading1_size,
                'bold': True,
                'align': 'left',
                'page_break': False
            },
            'heading2': {
                'font_size': heading2_size,
                'bold': True,
                'align': 'left',
                'page_break': False
            },
            'heading3': {
                'font_size': heading3_size,
                'bold': True,
                'align': 'left',
                'page_break': False
            },
            'heading_number_style': heading_number_style
        }
        print(f"   [추가] styles 규칙 집계 완료 (H1:{heading1_size}pt, H2:{heading2_size}pt, H3:{heading3_size}pt)")
    else:
        print(f"   [경고] styles 정보가 없습니다. candidates에서 styles를 찾을 수 없습니다.")
        # styles가 없어도 빈 딕셔너리로 추가 (AI 검증을 위해)
        company_rules['styles'] = {}
    
    # company_rules에 styles가 추가되었는지 확인
    print(f"   [디버깅] company_rules에 'styles' 키 존재: {'styles' in company_rules}")
    if 'styles' in company_rules:
        print(f"   [디버깅] company_rules['styles'] 내용: {list(company_rules['styles'].keys())}")
    
    # company_rules는 메모리에서만 사용 (파일로 저장하지 않음)
    print(f"   [완료] 회사 규칙 산출 완료")
    print(f"   - 기본 폰트: {company_rules['typography']['body']['name']}")
    print(f"   - 날짜 형식: {company_rules['format']['date']['primary']}")
    print(f"   - 신뢰도: {company_rules['report']['confidence']:.2f}")
    
    # ============================================
    # F 단계: base 규칙과 차이점 추출
    # ============================================
    print(f"\n[3/5] F 단계: base 규칙과 차이점 추출 중...")
    
    diff_rules_path = None
    
    # base 규칙 로드
    if not Path(base_rules_path).exists():
        print(f"[경고] 기본 규칙 파일을 찾을 수 없습니다: {base_rules_path}")
        print(f"     차이점 추출을 건너뜁니다. company_rules를 사용합니다.")
        # base가 없으면 company_rules를 차이점으로 사용
        differences = company_rules
        differences.setdefault("metadata", {}).update({
            "type": "diff_rules",
            "description": "base 규칙 없이 회사 규칙만 사용",
            "company": company_name,
            "extracted_at": datetime.now().isoformat(),
        })
    else:
        with open(base_rules_path, 'r', encoding='utf-8') as f:
            base_rules = json.load(f)
        
        # 디버깅: company_rules에 styles가 있는지 확인
        print(f"\n   [디버깅] company_rules 키: {sorted(company_rules.keys())}")
        if 'styles' in company_rules:
            print(f"   [디버깅] company_rules['styles']: {company_rules['styles']}")
        if 'styles' in base_rules:
            print(f"   [디버깅] base_rules['styles']: {base_rules['styles']}")
        else:
            print(f"   [디버깅] base_rules에 'styles' 키가 없습니다.")
        
        # 차이점 추출
        differences = extract_differences(base_rules, company_rules)
        
        # 디버깅: base와 차이점 키 확인
        base_keys = set(base_rules.keys()) - {'metadata'}
        diff_keys = set(differences.keys())
        print(f"\n   [디버깅] base 규칙 키 수: {len(base_keys)}")
        print(f"   [디버깅] 차이점 키 수: {len(diff_keys)}")
        print(f"   [디버깅] 차이점 키: {sorted(diff_keys)}")
        if 'styles' in differences:
            print(f"   [디버깅] 차이점에 'styles' 포함됨: {list(differences['styles'].keys())}")
        else:
            print(f"   [디버깅] 차이점에 'styles' 없음 (base와 동일하거나 제외됨)")
        
        # 차이점 요약
        if differences:
            print(f"\n   [차이점 요약:]")
            if 'typography' in differences:
                typo = differences.get('typography', {})
                if 'body' in typo:
                    print(f"   - 본문 폰트: {typo['body'].get('name', 'N/A')}")
            if 'format' in differences:
                fmt = differences.get('format', {})
                if 'date' in fmt:
                    print(f"   - 날짜 형식: {fmt['date'].get('primary', 'N/A')}")
            # numbering은 공문서 표준이므로 차이점에서 제외됨 (base 규칙 사용)
        else:
            print(f"   [참고] base 규칙과 차이점이 없습니다.")
        
        # AI 검증 (차이점이 있고 복잡한 규칙인 경우)
        # AI 검증 조건 확인 (디버깅)
        print(f"\n   [AI 검증 조건 확인]")
        print(f"   - AI 활성화: {AI_RULE_EXTRACTION.get('enabled', False)}")
        print(f"   - API 키 존재: {bool(AI_RULE_EXTRACTION.get('api_key', ''))}")
        print(f"   - 차이점에 styles 포함: {'styles' in differences}")
        print(f"   - 차이점에 replacements 포함: {'replacements' in differences}")
        print(f"   - styles 검증 활성화: {AI_RULE_EXTRACTION.get('validate_rules', {}).get('styles', False)}")
        print(f"   - replacements 검증 활성화: {AI_RULE_EXTRACTION.get('validate_rules', {}).get('replacements', False)}")
        
        should_validate = should_validate_with_ai(differences)
        print(f"   - AI 검증 필요 여부: {should_validate}")
        
        if should_validate:
            print("\n   [AI 검증 모드 활성화]")
            
            # 대표 문서의 JSON 데이터 로드 (첫 번째 문서 사용)
            representative_json_data = None
            doc_dirs = sorted(company_dir.glob("doc_*"))
            if doc_dirs:
                first_doc_dir = doc_dirs[0]
                # flattened_document.json 우선 시도
                flattened_path = first_doc_dir / "flattened_document.json"
                merged_path = first_doc_dir / "merged_json.json"
                
                if flattened_path.exists():
                    try:
                        with open(flattened_path, 'r', encoding='utf-8') as f:
                            representative_json_data = json.load(f)
                        print(f"   [대표 문서] {first_doc_dir.name}/flattened_document.json 로드")
                    except Exception as e:
                        print(f"   [경고] flattened_document.json 로드 실패: {e}")
                
                # merged_json.json 폴백
                if not representative_json_data and merged_path.exists():
                    try:
                        with open(merged_path, 'r', encoding='utf-8') as f:
                            merged_data = json.load(f)
                            # merged 데이터를 json_data 형식으로 변환
                            representative_json_data = {"merged": merged_data}
                        print(f"   [대표 문서] {first_doc_dir.name}/merged_json.json 로드")
                    except Exception as e:
                        print(f"   [경고] merged_json.json 로드 실패: {e}")
            
            # candidates에서 DocumentRules 형식의 규칙 추출 (AI 검증용)
            code_rules_dict_for_ai = None
            if candidates_list:
                # 첫 번째 candidate를 사용 (대표 문서)
                first_candidate = candidates_list[0]
                # candidate는 이미 DocumentRules.to_dict() 형식
                # metadata 제외하고 사용
                code_rules_dict_for_ai = {k: v for k, v in first_candidate.items() if k != 'metadata'}
            
            if representative_json_data and code_rules_dict_for_ai:
                try:
                    # ai_validate_differences는 DocumentRules 형식의 code_rules_dict를 기대함
                    differences = ai_validate_differences(
                        representative_json_data,
                        differences,
                        base_rules,
                        code_rules_dict_for_ai  # DocumentRules 형식의 규칙 딕셔너리
                    )
                    print("   [완료] AI 검증 완료")
                except Exception as e:
                    print(f"   [경고] AI 검증 실패, 코드 결과 사용: {e}")
                    import traceback
                    traceback.print_exc()
            else:
                if not representative_json_data:
                    print("   [경고] 대표 문서 JSON 데이터를 찾을 수 없어 AI 검증을 건너뜁니다.")
                if not code_rules_dict_for_ai:
                    print("   [경고] candidates 규칙 데이터를 찾을 수 없어 AI 검증을 건너뜁니다.")
        
        # 메타데이터 추가
        differences.setdefault("metadata", {}).update({
            "type": "diff_rules",
            "description": "base 규칙과의 차이점만 포함한 규칙",
            "base_version": base_rules.get("metadata", {}).get("version", "v5"),
            "company": company_name,
            "base_rules": str(base_rules_path),
            "extracted_at": datetime.now().isoformat(),
        })
    
    # diff_rules.json 저장 (output/{company}/diff_rules.json)
    diff_rules_path = company_dir / "diff_rules.json"
    with open(diff_rules_path, 'w', encoding='utf-8') as f:
        json.dump(differences, f, ensure_ascii=False, indent=2)
    
    print(f"   [완료] diff_rules.json 저장: {diff_rules_path}")
    print(f"   - base 규칙과의 차이점만 포함")
    
    # ============================================
    # G 단계: LLM용 형식으로 변환
    # ============================================
    print(f"\n[4/5] G 단계: LLM용 형식으로 변환 중...")
    
    # diff_rules.json 사용
    input_rules_for_llm = diff_rules_path if diff_rules_path and diff_rules_path.exists() else None
    llm_rules_path = None
    numbering_dir_path = None
    
    if input_rules_for_llm and input_rules_for_llm.exists():
        llm_rules_path, numbering_dir_path = convert_rules_to_llm_format(
            str(input_rules_for_llm),
            output_dir=output_dir,
            company_name=company_name,
            report_format=report_format,
            base_rules_path=base_rules_path,
            job_id=job_id
        )
        
        if llm_rules_path:
            print(f"   [완료] LLM용 규칙 변환 완료: {llm_rules_path}")
    else:
        print(f"   [경고] 변환할 규칙 파일을 찾을 수 없습니다.")
    
    # ============================================
    # H 단계: 템플릿 추출 및 고정 (선택사항)
    # ============================================
    print(f"\n[5/6] H 단계: 템플릿 추출 및 고정 중...")
    
    try:
        # 1. 템플릿 요소 수집
        template_aggregator = TemplateAggregator()
        source_documents = []
        
        for candidate_file in candidate_files:
            with open(candidate_file, 'r', encoding='utf-8') as f:
                candidate_data = json.load(f)
            
            # template_elements는 DocumentRules에 포함되어 있음
            layout_elements = candidate_data.get('template_elements', [])
            doc_id = candidate_file.stem.replace('candidates_', '')
            
            if not layout_elements:
                print(f"   [경고] {doc_id}: template_elements가 비어있습니다.")
                continue
            
            print(f"   [디버깅] {doc_id}: {len(layout_elements)}개 요소 추출됨")
            
            doc_date = None  # TODO: 메타데이터에서 날짜 추출
            publisher = company_name  # 발행자 정보
            
            template_aggregator.add_document(layout_elements, doc_id, doc_date, publisher)
            source_documents.append(doc_id)
        
        if source_documents:
            print(f"   [디버깅] 처리된 문서 수: {len(source_documents)}개")
            
            # total_docs 먼저 정의 (다른 곳에서 사용되기 전에)
            total_docs = len(source_documents)
            
            # 2. 집계
            stats_by_fingerprint = template_aggregator.aggregate()
            print(f"   [디버깅] 집계된 고유 요소 수: {len(stats_by_fingerprint)}개")
            
            # 집계 통계 출력
            if stats_by_fingerprint:
                count_distribution = {}
                ratio_distribution = {}
                for fp, stats in stats_by_fingerprint.items():
                    # 실제 문서 수 (document_ids의 개수)
                    actual_doc_count = len(stats.document_ids) if stats.document_ids else stats.count
                    actual_ratio = actual_doc_count / total_docs if total_docs > 0 else 0
                    
                    count_distribution[actual_doc_count] = count_distribution.get(actual_doc_count, 0) + 1
                    ratio_key = f"{actual_ratio*100:.0f}%"
                    ratio_distribution[ratio_key] = ratio_distribution.get(ratio_key, 0) + 1
                
                print(f"   [디버깅] 요소별 문서 출현 횟수 분포:")
                for count, num_elements in sorted(count_distribution.items()):
                    ratio = count / total_docs * 100 if total_docs > 0 else 0
                    print(f"      - {count}개 문서 ({ratio:.0f}%): {num_elements}개 요소")
            
            # 3. 승격 후보 추출 (문서 수에 따라 동적 조정)
            
            # 문서 수에 따른 최소 문서 수 임계치 동적 계산
            # 비율과 절대값을 모두 고려: 최소 문서 수와 최소 비율을 동시에 만족해야 함
            if total_docs == 2:
                min_docs = 2  # 모든 문서에서 나타나야 함 (100%)
                min_support_ratio = 1.0
            elif total_docs == 3:
                min_docs = 2  # 2개 이상 (66%)
                min_support_ratio = 0.66
            elif total_docs == 4:
                min_docs = 2  # 2개 이상 (50%)
                min_support_ratio = 0.50
            elif total_docs <= 6:
                min_docs = max(2, total_docs // 2)  # 절반 이상
                min_support_ratio = 0.50
            elif total_docs <= 10:
                min_docs = max(3, int(total_docs * 0.5))  # 50% 이상, 최소 3개
                min_support_ratio = 0.50
            else:
                # 10개 이상: 최소 50% 이상이면서 최소 5개 이상
                min_docs = max(5, int(total_docs * 0.5))
                min_support_ratio = 0.50
            
            print(f"   [디버깅] 최소 문서 수 임계치: {min_docs}개 이상 (총 {total_docs}개 문서, {min_support_ratio*100:.0f}% 이상)")
            
            candidates = template_aggregator.get_promotion_candidates(
                stats_by_fingerprint, 
                min_documents=min_docs,
                min_support_ratio=min_support_ratio
            )
            
            # 4. 템플릿 고정
            freezer = TemplateFreezer(output_dir=str(company_dir))
            
            # 요소와 통계 매핑
            required_data = {}
            optional_data = {}
            excluded_data = {}
            
            for candidate_file in candidate_files:
                with open(candidate_file, 'r', encoding='utf-8') as f:
                    candidate_data = json.load(f)
                
                layout_elements = candidate_data.get('template_elements', [])
                for elem in layout_elements:
                    fingerprint = elem.get('fingerprint')
                    if not fingerprint:
                        continue
                    
                    if fingerprint in candidates['required']:
                        required_data[fingerprint] = {
                            'element': elem,
                            'stats': candidates['required'][fingerprint],
                        }
                    elif fingerprint in candidates['optional']:
                        optional_data[fingerprint] = {
                            'element': elem,
                            'stats': candidates['optional'][fingerprint],
                        }
                    elif fingerprint in candidates['excluded']:
                        excluded_data[fingerprint] = {
                            'element': elem,
                            'stats': candidates['excluded'][fingerprint],
                        }
            
            # 템플릿 고정
            template_path = freezer.freeze_template(
                publisher=company_name or "unknown",
                required_elements=required_data,
                optional_elements=optional_data,
                excluded_elements=excluded_data,
                source_documents=source_documents,
            )
            
            print(f"   [완료] 템플릿 고정 완료: {template_path}")
            print(f"   - 필수 요소: {len(required_data)}개")
            print(f"   - 선택 요소 (승인 큐): {len(optional_data)}개")
            print(f"   - 제외 요소: {len(excluded_data)}개")
            
            # 제외 요소 통계 출력
            if excluded_data:
                excluded_reasons = candidates.get('_excluded_reasons', {})
                threshold_confidence = 0.85 if total_docs < 5 else 0.80
                
                print(f"\n   [제외 이유 통계]")
                print(f"     - 문서 수 부족 (< {min_docs}개): {excluded_reasons.get('insufficient_docs', 0)}개")
                print(f"     - 신뢰도 낮음 (< {threshold_confidence}): {excluded_reasons.get('low_confidence', 0)}개")
                print(f"     - 지원도 낮음 (< 70%): {excluded_reasons.get('low_support', 0)}개")
            
            # 템플릿 정보를 review.json에 추가
            if llm_rules_path and Path(llm_rules_path).exists():
                add_template_to_review_json(llm_rules_path, template_path, company_name or "unknown")
        else:
            print(f"   [건너뜀] 템플릿 요소가 없습니다.")
    
    except Exception as e:
        print(f"   [경고] 템플릿 추출 실패: {e}")
        import traceback
        traceback.print_exc()
    
    # ============================================
    # 완료
    # ============================================
    print(f"\n[6/6] 파이프라인 완료!")
    print(f"{'='*60}")
    print(f"\n[생성된 파일:]")
    if diff_rules_path and diff_rules_path.exists():
        print(f"   - diff_rules.json: {diff_rules_path} (★ 차이점 규칙)")
    if llm_rules_path and Path(llm_rules_path).exists():
        print(f"   - LLM용 규칙: {llm_rules_path}")
    print(f"\n[회사 폴더:] {company_dir}")
    print(f"{'='*60}\n")

