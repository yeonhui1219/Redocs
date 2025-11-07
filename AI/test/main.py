"""
문서 보고서 형식 자동화 시스템
- DOCX/HWPX → JSON 변환 및 규칙 추출
- 텍스트 + 규칙 → DOCX 생성
"""
import argparse
import sys
import json
from pathlib import Path
from typing import Optional, Tuple
from datetime import datetime
from dataclasses import asdict

from converter.docx_to_json import convert_docx_to_json
from converter.hwpx_to_json import convert_hwpx_to_json
from analyzer.rule_extractor import extract_rules
from analyzer.rules import DocumentRules
from utils.file_handler import write_json, read_json, ensure_dir
from utils.rule_merger import load_and_merge_rules, extract_differences, save_custom_rules, deep_merge
from utils.rules_normalizer import RulesNormalizer
from utils.rules_aggregator import RulesAggregator
from utils.template_aggregator import TemplateAggregator
from utils.template_freezer import TemplateFreezer
from utils.template_applier import TemplateApplier


# ===== convert_rules.py 로직 통합 =====

def _add_template_to_review_json(review_json_path: str, template_path: str, publisher: str):
    """
    review.json에 템플릿 정보 추가
    
    Args:
        review_json_path: review.json 파일 경로
        template_path: 템플릿 JSON 파일 경로
        publisher: 발행자 이름
    """
    try:
        # review.json 읽기
        with open(review_json_path, 'r', encoding='utf-8') as f:
            review_data = json.load(f)
        
        if not isinstance(review_data, list):
            print(f"   [경고] review.json 형식이 예상과 다릅니다. 템플릿 정보를 추가하지 않습니다.")
            return
        
        # 템플릿 파일 읽기
        template_path_obj = Path(template_path)
        if not template_path_obj.exists():
            print(f"   [경고] 템플릿 파일을 찾을 수 없습니다: {template_path}")
            return
        
        with open(template_path, 'r', encoding='utf-8') as f:
            template_data = json.load(f)
        
        # 템플릿 정보를 review.json 형식으로 변환
        # 템플릿 메타 정보
        review_data.append({
            "title": "공문서 작성법",
            "section": "template-metadata",
            "content": json.dumps({
                "version": template_data.get("version", ""),
                "publisher": template_data.get("publisher", publisher),
                "created_at": template_data.get("created_at", ""),
                "total_documents": template_data.get("total_documents", 0),
                "total_elements": len(template_data.get("elements", [])),
            }, ensure_ascii=False, indent=2)
        })
        
        # 템플릿 요소들 (필수 요소만)
        elements = template_data.get("elements", [])
        if elements:
            # 요소들을 그룹화하여 추가
            elements_by_type = {}
            for elem in elements:
                elem_type = elem.get("type", "unknown")
                if elem_type not in elements_by_type:
                    elements_by_type[elem_type] = []
                # 이미지/로고의 경우 추가 정보 포함
                elem_data = {
                    "page": elem.get("page", 0),
                    "type": elem_type,
                    "position": {
                        "x_pct": elem.get("x_pct", 0),
                        "y_pct": elem.get("y_pct", 0),
                        "width_pct": elem.get("width_pct"),
                        "height_pct": elem.get("height_pct"),
                    }
                }
                
                # 텍스트 요소
                if elem_type == "text":
                    elem_data["text_norm"] = elem.get("text_norm", "")
                    elem_data["text"] = elem.get("text", "")
                    elem_data["font"] = elem.get("font", {})
                # 이미지/로고 요소
                elif elem_type in ["image", "logo"]:
                    elem_data["sha1"] = elem.get("text_norm", "")  # SHA1 해시
                    elem_data["fingerprint"] = elem.get("fingerprint", "")
                    # 이미지 파일 경로 정보 (있는 경우)
                    if "filename" in elem:
                        elem_data["filename"] = elem.get("filename")
                
                elements_by_type[elem_type].append(elem_data)
            
            # 타입별로 추가
            for elem_type, elem_list in elements_by_type.items():
                review_data.append({
                    "title": "공문서 작성법",
                    "section": f"template-elements-{elem_type}",
                    "content": json.dumps(elem_list, ensure_ascii=False, indent=2)
                })
        
        # review.json 저장
        with open(review_json_path, 'w', encoding='utf-8') as f:
            json.dump(review_data, f, ensure_ascii=False, indent=2)
        
        print(f"   [완료] 템플릿 정보를 review.json에 추가했습니다.")
        print(f"   - 템플릿 요소 수: {len(elements)}개")
        
    except Exception as e:
        print(f"   [경고] review.json에 템플릿 정보 추가 실패: {e}")
        import traceback
        traceback.print_exc()

def convert_rules_to_llm_format(input_rules_path: str, output_dir: str = "data", company_name: Optional[str] = None, report_format: Optional[str] = None, base_rules_path: Optional[str] = None, job_id: Optional[str] = None) -> Optional[Tuple[str, str]]:
    """
    규칙 JSON을 LLM/RAG용 형식으로 변환
    
    Args:
        input_rules_path: 입력 규칙 JSON 파일 경로 (diff_rules.json)
        output_dir: 출력 디렉토리 (기본값: "data")
        company_name: 회사명 (출력 경로에 사용)
        report_format: 보고서 형식 (출력 경로에 사용)
        base_rules_path: base 규칙 파일 경로 (하위 호환성, 현재는 사용하지 않음)
        job_id: 작업 ID (출력 경로에 포함, 선택사항)
        
    Returns:
        (rules_json_path, numbering_dir_path) 튜플
    """
    def add_doc(docs, section_name, text):
        text = (text or "").strip()
        if not text:
            return
        docs.append({
            "title": "공문서 작성법",
            "section": section_name,
            "content": text,
        })
    
    def flatten(docs, name, node):
        # 문자열/숫자
        if isinstance(node, (str, int, float)):
            add_doc(docs, name, str(node))
            return
        
        # 리스트
        if isinstance(node, list):
            if not node:
                return
            if all(isinstance(x, str) for x in node):
                add_doc(docs, name, "\n".join(node))
                return
            if all(isinstance(x, dict) for x in node):
                lines = []
                for item in node:
                    if "rule" in item:
                        lines.append(str(item["rule"]))
                    elif "ensure" in item:
                        lines.append(str(item["ensure"]))
                    elif "description" in item:
                        lines.append(str(item["description"]))
                    elif "text" in item:
                        lines.append(str(item["text"]))
                    else:
                        lines.append(json.dumps(item, ensure_ascii=False))
                add_doc(docs, name, "\n".join(lines))
                return
            for idx, item in enumerate(node, start=1):
                flatten(docs, f"{name}-{idx}", item)
            return
        
        # 딕셔너리
        if isinstance(node, dict):
            if not node:
                # 빈 딕셔너리는 건너뛰기
                return
            if "description" in node and isinstance(node["description"], str):
                add_doc(docs, f"{name}-description", node["description"])
            for key, val in node.items():
                if key in ("metadata",):
                    continue
                if key == "description":
                    continue
                child = key if not name else f"{name}-{key}"
                flatten(docs, child, val)
    
    def extract_numbering_schemas(data: dict, numbering_dir: Path):
        """numbering.schema_set을 별도 파일로 분리 저장"""
        numbering_dir.mkdir(parents=True, exist_ok=True)
        
        numbering = data.get("numbering")
        if not isinstance(numbering, dict):
            print("   ℹ️ numbering 블록이 없어 번호체계를 추출하지 않았습니다.")
            return
        
        schema_set = numbering.get("schema_set")
        if schema_set is None:
            print("   ℹ️ numbering.schema_set이 없어 번호체계를 추출하지 않았습니다.")
            return
        
        created = 0
        
        # case 1) dict: {"kdi": {...}, "default": {...}}
        if isinstance(schema_set, dict):
            for org, schema in schema_set.items():
                if not isinstance(schema, dict):
                    continue
                out = numbering_dir / f"{org}.json"
                with open(out, 'w', encoding='utf-8') as f:
                    json.dump(schema, f, ensure_ascii=False, indent=2)
                created += 1
        
        # case 2) list: [{"org": "kdi", ...}, {"org": "default", ...}]
        elif isinstance(schema_set, list):
            for item in schema_set:
                if not isinstance(item, dict):
                    continue
                org = item.get("org") or item.get("name") or "default"
                schema = {k: v for k, v in item.items() if k not in ("org", "name")}
                out = numbering_dir / f"{org}.json"
                with open(out, 'w', encoding='utf-8') as f:
                    json.dump(schema, f, ensure_ascii=False, indent=2)
                created += 1
        else:
            print(f"   ⚠️ numbering.schema_set 타입 미지원: {type(schema_set)}")
            return
        
        if created > 0:
            print(f"   ✅ numbering.schema_set {created}개 → {numbering_dir} 생성 완료")
    
    # 규칙 파일 로드
    input_path = Path(input_rules_path)
    if not input_path.exists():
        print(f"   [경고] 규칙 파일을 찾을 수 없습니다: {input_rules_path}")
        return None, None
    
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # numbering은 base 규칙을 기본으로 사용하므로 별도로 포함하지 않음
    
    # 출력 경로 설정
    output_path = Path(output_dir)
    if company_name and report_format:
        if job_id:
            # output/{type}/{company}/{jobId}/review.json (jobId 포함)
            rules_dir = output_path / report_format / company_name / job_id
            numbering_dir = output_path / report_format / company_name / job_id
        else:
            # output/{type}/{company}/review.json (jobId 없음, 하위 호환성)
            rules_dir = output_path / report_format / company_name
            numbering_dir = output_path / report_format / company_name
    elif company_name:
        # output/rules/{company_name}/review.json (하위 호환성)
        rules_dir = output_path / "rules" / company_name
        numbering_dir = output_path / "numbering" / company_name
    else:
        rules_dir = output_path / "rules"
        numbering_dir = output_path / "numbering"
    
    rules_dir.mkdir(parents=True, exist_ok=True)
    
    # 1) 평탄화하여 LLM/RAG용 규칙 생성
    # numbering도 포함하여 모든 정보를 평탄화
    docs = []
    
    for top_key, top_val in data.items():
        if top_key == "metadata":
            continue
        # numbering도 평탄화하여 rules 배열에 포함
        flatten(docs, top_key, top_val)
    
    # review.json 저장 (평탄화된 배열 형태로 LLM/RAG 활용 용이)
    rules_json_path = rules_dir / "review.json"
    with open(rules_json_path, 'w', encoding='utf-8') as f:
        json.dump(docs, f, ensure_ascii=False, indent=2)
    
    print(f"   [완료] LLM용 규칙 변환 완료: {rules_json_path}")
    print(f"   - 변환된 규칙 수: {len(docs)}개")
    if docs:
        print(f"   - 예시 3개:")
        for d in docs[:3]:
            first_line = d["content"].splitlines()[0] if d["content"] else ""
            print(f"     • {d['section']}: {first_line[:60]}...")
    
    # 2) 번호체계 추출 (하위 호환성을 위해 유지, 하지만 review.json에 이미 포함됨)
    extract_numbering_schemas(data, numbering_dir)
    
    return str(rules_json_path), str(numbering_dir)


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
    
    # merged 데이터도 json_data에 포함 (폰트 추출 등에 필요)
    if isinstance(json_data, dict) and 'merged' not in json_data:
        merged_data = converted_data.get('merged')
        if merged_data:
            json_data['merged'] = merged_data
    
    # 2. 규칙 추출
    print("\n[서식 규칙 추출 중...]")
    rules = extract_rules(json_data, base_rules)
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


def mode_batch(input_dir: str, output_dir: str, base_rules_path: str = "base_public_v5.json", company_name: str = None):
    """
    모드 3: 여러 문서 일괄 처리 (B 단계: 문서별 규칙 추출)
    
    Args:
        input_dir: 입력 디렉토리 (DOCX/HWPX 파일들)
        output_dir: 출력 디렉토리
        base_rules_path: 기본 규칙 파일 경로
        company_name: 회사 이름 (폴더명으로 사용, 없으면 "company" 사용)
    """
    input_path = Path(input_dir)
    if not input_path.exists():
        raise ValueError(f"입력 디렉토리가 존재하지 않습니다: {input_dir}")
    
    # 지원하는 파일 형식
    supported_exts = ['.docx', '.hwpx']
    
    # 파일 목록 수집
    input_files = []
    for ext in supported_exts:
        input_files.extend(input_path.glob(f"*{ext}"))
    
    if not input_files:
        print(f"[경고] {input_dir}에서 DOCX/HWPX 파일을 찾을 수 없습니다.")
        return
    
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
            
            # 변환
            file_ext = input_file.suffix.lower()
            if file_ext == '.docx':
                converted_data = convert_docx_to_json(str(input_file), str(file_output_dir))
            else:  # .hwpx
                converted_data = convert_hwpx_to_json(str(input_file), str(file_output_dir))
            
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


def mode_pipeline(input_dir: str, output_dir: str, base_rules_path: str = "base_public_v5.json", 
                  company_name: str = None, strict_mode: bool = False, report_format: str = None, job_id: str = None):
    """
    모드 4: 전체 파이프라인 실행 (B~F 단계)
    - B 단계: 문서별 규칙 추출 (candidates_*.json)
    - C 단계: 정규화
    - D 단계: 집계/통계 (corpus_stats.json)
    - E 단계: 합의 규칙 산출 (company_rules.json)
    - F 단계: base + 차이점 병합 (merged_rules.json)
    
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
        
        # 차이점 추출
        differences = extract_differences(base_rules, company_rules)
        
        # 디버깅: base와 차이점 키 확인
        base_keys = set(base_rules.keys()) - {'metadata'}
        diff_keys = set(differences.keys())
        print(f"\n   [디버깅] base 규칙 키 수: {len(base_keys)}")
        print(f"   [디버깅] 차이점 키 수: {len(diff_keys)}")
        print(f"   [디버깅] 차이점 키: {sorted(diff_keys)}")
        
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
            total_docs = len(source_documents)
            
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
                _add_template_to_review_json(llm_rules_path, template_path, company_name or "unknown")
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


def main():
    parser = argparse.ArgumentParser(
        description="문서 보고서 형식 자동화 시스템 (DOCX/HWPX 지원)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  # 1단계: 단일 문서에서 규칙 추출
  python main.py extract input.docx output_dir/
  python main.py extract input.hwpx output_dir/
  
  # 1단계 (일괄): 여러 문서에서 규칙 추출
  python main.py batch input/ output/
  
  # 2단계: 규칙 집계 (C~E 단계)
  python scripts/rules_aggregate.py output/company/candidates output/company/aggregated/
  
  # 3단계: base 대비 차이 추출 (F 단계)
  python scripts/rules_diff.py output/company/aggregated/company_rules.json base_public_v4.json output/company/aggregated/company_diff.json
  
  # [통합 모드] 전체 파이프라인 한 번에 실행 (B~F 단계)
  python main.py pipeline input/ output/ --company 삼성전자
  python main.py pipeline input/ output/ --company 삼성전자 --strict  # 엄격형 모드
  
  # 텍스트에 규칙 적용하여 DOCX 생성
  python main.py apply input.txt output/company/aggregated/company_diff.json output.docx
        """
    )
    
    subparsers = parser.add_subparsers(dest='mode', help='작업 모드')
    
    # extract 모드
    parser_extract = subparsers.add_parser('extract', help='DOCX/HWPX에서 규칙 추출 (단일 파일)')
    parser_extract.add_argument('input_file', help='입력 파일 (DOCX 또는 HWPX)')
    parser_extract.add_argument('output', help='출력 디렉토리')
    
    # batch 모드
    parser_batch = subparsers.add_parser('batch', help='여러 문서 일괄 처리 (B 단계)')
    parser_batch.add_argument('input_dir', help='입력 디렉토리 (DOCX/HWPX 파일들)')
    parser_batch.add_argument('output', help='출력 디렉토리')
    parser_batch.add_argument('base_rules', nargs='?', default='base_public_v5.json', help='기본 규칙 파일 경로')
    parser_batch.add_argument('--company', '-c', dest='company_name', help='회사 이름 (폴더명으로 사용, 없으면 자동 결정)')
    
    # apply 모드
    parser_apply = subparsers.add_parser('apply', help='텍스트에 규칙 적용하여 DOCX 생성')
    parser_apply.add_argument('text', help='입력 텍스트 파일')
    parser_apply.add_argument('rules', help='규칙 JSON 파일 (custom_rules.json 또는 rules.json)')
    parser_apply.add_argument('output', help='출력 DOCX 파일')
    
    # pipeline 모드 (통합 파이프라인)
    parser_pipeline = subparsers.add_parser('pipeline', help='전체 파이프라인 실행 (B~F 단계)')
    parser_pipeline.add_argument('input_dir', help='입력 디렉토리 (DOCX/HWPX 파일들)')
    parser_pipeline.add_argument('output', help='출력 디렉토리')
    parser_pipeline.add_argument('base_rules', nargs='?', default='base_public_v5.json', help='기본 규칙 파일 경로')
    parser_pipeline.add_argument('--company', '-c', dest='company_name', help='회사 이름 (폴더명으로 사용)')
    parser_pipeline.add_argument('--strict', action='store_true', help='엄격형 모드 (공문, 지원도 ≥ 0.7)')
    
    args = parser.parse_args()
    
    if args.mode == 'extract':
        mode_extract(args.input_file, args.output)
    elif args.mode == 'batch':
        # batch 모드 인자 처리
        base_rules = getattr(args, 'base_rules', 'base_public_v4.json')
        company_name = getattr(args, 'company_name', None)
        mode_batch(args.input_dir, args.output, base_rules, company_name)
    elif args.mode == 'apply':
        mode_apply(args.text, args.rules, args.output)
    elif args.mode == 'pipeline':
        # pipeline 모드 인자 처리
        base_rules = getattr(args, 'base_rules', 'base_public_v4.json')
        company_name = getattr(args, 'company_name', None)
        strict_mode = getattr(args, 'strict', False)
        mode_pipeline(args.input_dir, args.output, base_rules, company_name, strict_mode)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
