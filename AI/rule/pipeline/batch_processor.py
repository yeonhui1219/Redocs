"""
B 단계: 문서별 규칙 추출
여러 문서를 일괄 처리하여 candidates_*.json 파일 생성
"""
import json
from pathlib import Path

from ..converter.docx_to_json import convert_docx_to_json
from ..converter.hwpx_to_json import convert_hwpx_to_json
from ..analyzer.rule_extractor import extract_rules
from ..utils.file_handler import ensure_dir


def mode_batch(input_dir: str, output_dir: str, base_rules_path: str = "base_public_v5.json", company_name: str = None):
    """
    여러 문서 일괄 처리 (B 단계: 문서별 규칙 추출)
    
    Args:
        input_dir: 입력 디렉토리 (DOCX/HWPX 파일들)
        output_dir: 출력 디렉토리
        base_rules_path: 기본 규칙 파일 경로
        company_name: 회사 이름 (폴더명으로 사용, 없으면 "company" 사용)
    
    Returns:
        (candidates_dir, company_dir) 튜플
    """
    input_path = Path(input_dir)
    if not input_path.exists():
        raise ValueError(f"입력 디렉토리가 존재하지 않습니다: {input_dir}")
    
    # 파일 목록 수집 (DOCX/HWPX 파일 포함)
    input_files = []
    
    # .docx 확장자 파일 찾기
    input_files.extend(input_path.glob("*.docx"))
    
    # .hwpx 확장자 파일 찾기
    input_files.extend(input_path.glob("*.hwpx"))
    
    # 확장자 없는 파일도 찾기 (S3에서 확장자 없이 업로드될 수 있음)
    all_files = list(input_path.glob("*"))
    for f in all_files:
        if f.is_file() and not f.suffix:  # 확장자가 없는 파일
            input_files.append(f)
    
    if not input_files:
        print(f"[경고] {input_dir}에서 처리할 파일을 찾을 수 없습니다.")
        return None, None
    
    print(f"\n[일괄 처리 시작]")
    print(f"   입력 디렉토리: {input_dir}")
    print(f"   출력 디렉토리: {output_dir}")
    print(f"   발견된 파일: {len(input_files)}개")
    
    # 출력 디렉토리 생성
    ensure_dir(output_dir)
    
    # 회사별 폴더 구조 생성
    if company_name:
        # 사용자가 지정한 회사 이름 사용
        company_folder_name = company_name
    else:
        # input_dir 이름이 "input"이면 기본값 사용, 아니면 input_dir 이름 사용
        input_dir_name = Path(input_dir).name
        if input_dir_name.lower() in ['input', 'inputs', 'documents', 'docs']:
            company_folder_name = "company"
        else:
            company_folder_name = input_dir_name
    
    company_dir = Path(output_dir) / company_folder_name
    company_dir.mkdir(parents=True, exist_ok=True)
    
    # candidates 디렉토리 (회사 폴더 내부)
    candidates_dir = company_dir / "candidates"
    candidates_dir.mkdir(parents=True, exist_ok=True)
    
    # base 규칙 로드
    base_rules = {}
    if Path(base_rules_path).exists():
        with open(base_rules_path, 'r', encoding='utf-8') as f:
            base_rules = json.load(f)
        print(f"\n[기본 규칙 로드 완료] {base_rules_path}")
    
    # 각 파일 처리
    for idx, input_file in enumerate(sorted(input_files), 1):
        print(f"\n[{idx}/{len(input_files)}] 처리 중: {input_file.name}")
        
        try:
            # 파일별 출력 디렉토리 (회사 폴더 내부)
            file_output_dir = company_dir / f"doc_{idx}"
            ensure_dir(str(file_output_dir))
            
            # 파일 확장자에 따라 적절한 변환 함수 선택
            file_ext = input_file.suffix.lower()
            if file_ext == '.hwpx':
                converted_data = convert_hwpx_to_json(str(input_file), str(file_output_dir))
            elif file_ext == '.docx' or not file_ext:
                # .docx 또는 확장자 없는 파일은 DOCX로 처리
                converted_data = convert_docx_to_json(str(input_file), str(file_output_dir))
            else:
                print(f"   [경고] 지원하지 않는 파일 형식: {file_ext}, 건너뜀")
                continue
            
            # JSON 데이터 준비
            flattened = converted_data.get('flattened')
            if isinstance(flattened, dict):
                json_data = flattened
            elif isinstance(flattened, str):
                with open(flattened, 'r', encoding='utf-8') as f:
                    json_data = json.load(f)
            else:
                merged = converted_data.get('merged')
                json_data = merged if merged else converted_data
            
            # merged 데이터 포함
            if isinstance(json_data, dict) and 'merged' not in json_data:
                merged_data = converted_data.get('merged')
                if merged_data:
                    json_data['merged'] = merged_data
            
            # 규칙 추출 (템플릿 요소 포함)
            rules = extract_rules(json_data, base_rules)
            company_rules_dict = rules.to_dict()
            
            # candidates_*.json 저장
            candidate_filename = f"candidates_{input_file.stem}.json"
            candidate_path = candidates_dir / candidate_filename
            
            # 메타데이터 추가
            candidate_data = {
                "metadata": {
                    "source_file": str(input_file),
                    "file_index": idx,
                    "total_files": len(input_files),
                },
                **company_rules_dict  # template_elements가 이미 포함됨
            }
            
            with open(candidate_path, 'w', encoding='utf-8') as f:
                json.dump(candidate_data, f, ensure_ascii=False, indent=2)
            
            print(f"   [완료] {candidate_filename} 저장")
            
        except Exception as e:
            print(f"   [오류] {input_file.name} 처리 실패: {e}")
            continue
    
    print(f"\n[일괄 처리 완료!]")
    print(f"   회사 폴더: {company_dir}")
    print(f"   Candidates 디렉토리: {candidates_dir}")
    
    # aggregated 디렉토리 경로 결정 (회사 폴더 내부)
    aggregated_dir = company_dir / "aggregated"
    
    print(f"   다음 단계: python scripts/rules_aggregate.py {candidates_dir} {aggregated_dir}")
    
    return candidates_dir, company_dir

