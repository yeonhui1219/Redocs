"""
규칙 포맷터 모듈
- 규칙 JSON을 LLM/RAG용 형식으로 변환
- 템플릿 정보를 review.json에 추가
"""
import json
from pathlib import Path
from typing import Optional, Tuple


def add_template_to_review_json(review_json_path: str, template_path: str, publisher: str):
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






