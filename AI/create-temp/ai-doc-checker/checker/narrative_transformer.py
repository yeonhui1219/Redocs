# /workspace/ai-doc-checker/checker/narrative_transformer.py
# 서술형 변환 모듈: 라벨 나열식 → 자연스러운 서술형 문단 변환

import re
import os
import requests
from typing import Dict, List, Any, Optional, Callable

# ──────────────────────────────────────────────────────────────────────────────
# 1. 공통 시스템 프롬프트
# ──────────────────────────────────────────────────────────────────────────────

NARRATIVE_SYSTEM_PROMPT = """
너는 한국어 조직 보고서 작성 보조 도구이다.

역할:
- 이미 작성된 보고서 문단이나 '라벨: 내용' 형식을, 결재용 보고서에 어울리는 자연스러운 서술형 문단으로 정리한다.
- 원문에 있는 정보와 의미, 문장 순서를 최대한 유지한다.
- 존댓말 공문서체(합니다/입니다/됩니다/바랍니다)를 사용한다.

제약:
- 새로운 숫자, 비율, 기관명 등 구체적인 사실은 만들지 않는다.
- 다만 문단의 의미를 분명하게 하기 위해 1문장 정도의 요약/정리 문장은 추가할 수 있다.
- 전체 길이는 원문 대비 1.2~1.5배 정도까지만 늘린다.
- 원문에 있는 핵심 표현(주요 키워드, 지표, 필요성 등)은 반드시 포함한다.
- 라벨 이름(예: "보고 목적:", "주요 이슈:")은 출력에 포함하지 않는다.
- 불릿이나 번호는 사용하지 않는다.
- 최종 출력은 순수한 서술형 문단만 작성한다.
""".strip()

# ──────────────────────────────────────────────────────────────────────────────
# 2. 섹션별 Config 및 프롬프트 빌더
# ──────────────────────────────────────────────────────────────────────────────

def build_prompt_background_and_purpose(text_block: str) -> str:
    """2번 - 추진 배경 및 목적"""
    return f"""
[원문]

{text_block}

[지시]

위 원문을 바탕으로 다음 조건을 만족하는 단일 문단을 작성해 주세요.

- '보고 목적:', '보고 배경:', '주요 이슈 및 필요성:' 같은 라벨 이름은 출력에 포함하지 않습니다.
- 각 문장의 정보와 대략적인 순서를 유지한 채, 자연스럽게 이어지는 서술형 문단으로 합칩니다.
- 첫 문장에서는 최근 상황 또는 배경을 간단히 설명해 주세요.
- 이어지는 문장에서 이 보고서의 목적을 '본 보고서는 ~을 목적으로 합니다.' 형태로 명확히 밝혀 주세요.
- 필요하다면 문단 끝에 1문장 정도를 추가하여 이 내용의 의미나 기대 효과를 정리해 주세요.
- 조사, 어미, 접속어는 자연스럽게 다듬되, 핵심 의미는 절대 바꾸지 않습니다.
- 최종 출력은 하나의 문단만 작성하고, 불릿이나 번호는 사용하지 마세요.
""".strip()

def build_prompt_situation_and_metrics(text_block: str) -> str:
    """3번 - 현재 상황 요약 + 주요 지표/트렌드"""
    return f"""
[원문]

{text_block}

[지시]

위 원문을 바탕으로 다음 조건을 만족하는 1~2개의 문장으로 된 짧은 문단을 작성해 주세요.

- '현재 상황 요약:', '주요 지표, 수치, 트렌드:' 같은 라벨 이름은 출력에 포함하지 않습니다.
- 첫 문장에서는 현재 상황을 요약해서 설명해 주세요.
- 다음 문장에서는 그 상황을 뒷받침하는 주요 지표나 수치를 자연스럽게 이어서 설명해 주세요.
- 새로운 수치나 지표는 만들지 말고, 원문에 있는 수치만 사용합니다.
- 최종 출력은 하나의 짧은 문단만 작성하고, 불릿이나 번호는 사용하지 마세요.
""".strip()

def build_prompt_results_and_implications(text_block: str) -> str:
    """4번 - 결과 및 시사점"""
    return f"""
[원문]

{text_block}

[지시]

위 원문을 바탕으로 '결과 및 시사점'에 해당하는 서술형 문단 1개를 작성해 주세요.

- 조사 결과로 확인된 긍정적인 부분과 개선이 필요한 부분을 함께 정리해 주세요.
- 이 결과가 무엇을 의미하는지, 조직이나 제품 측면에서 어떤 시사점이 있는지 자연스럽게 설명해 주세요.
- 새로운 수치나 사실은 만들지 말고, 원문에 있는 내용을 바탕으로만 서술하세요.
- 필요하다면 마지막 문장에서 향후 대응 방향에 대한 간단한 언급을 덧붙여 주세요.
- 최종 출력은 하나의 문단만 작성해 주세요.
""".strip()

def build_prompt_action_plan(text_block: str) -> str:
    """5번 - 개선 방안 및 실행 계획"""
    return f"""
[원문]

{text_block}

[지시]

위 원문을 바탕으로 '개선 방안 및 실행 계획'을 설명하는 서술형 문단 1개를 작성해 주세요.

- 어떤 관점(제품, 가격, 마케팅 등)에서 어떤 개선을 추진하려는지 정리해 주세요.
- 실행 순서나 담당 주체가 자연스럽게 드러나도록 서술해 주세요.
- 새로운 정책이나 일정은 만들지 말고, 원문에 암시된 범위 내에서만 표현해 주세요.
- 마지막 문장에서는 계획의 기대 효과를 간단히 언급해 주세요.
- 최종 출력은 하나의 문단만 작성해 주세요.
""".strip()

def build_prompt_conclusion(text_block: str) -> str:
    """6번 - 결론 및 요청 사항"""
    return f"""
[원문]

{text_block}

[지시]

위 원문을 바탕으로 '결론 및 요청 사항'을 정리한 서술형 문단 1개를 작성해 주세요.

- 이번 조사의 핵심 결론을 1~2문장으로 요약해 주세요.
- 이어서 조직 차원에서 필요한 조치나 검토·승인 요청 사항을 자연스럽게 서술해 주세요.
- 존댓말 공문서체(합니다/드립니다/요청드립니다 등)를 사용해 주세요.
- 최종 출력은 하나의 문단만 작성해 주세요.
""".strip()

# ──────────────────────────────────────────────────────────────────────────────
# 3. 섹션 Config 정의
# ──────────────────────────────────────────────────────────────────────────────

NARRATIVE_SECTION_CONFIG = {
    "추진 배경 및 목적": {
        "keywords": ["추진", "배경", "목적"],
        "min_labels": 2,
        "max_paragraphs": 1,
        "prompt_builder": build_prompt_background_and_purpose
    },
    "조사 결과 요약": {
        "keywords": ["조사", "결과", "요약"],
        "min_labels": 1,
        "max_paragraphs": 2,
        "prompt_builder": build_prompt_results_and_implications
    },
    "시사점 및 개선 방향": {
        "keywords": ["시사점", "개선", "방향"],
        "min_labels": 1,
        "max_paragraphs": 1,
        "prompt_builder": build_prompt_action_plan
    },
    "현재 상황 요약": {
        "keywords": ["현재", "상황", "요약"],
        "target_labels": ["현재 상황 요약", "주요 지표, 수치, 트렌드"],
        "prompt_builder": build_prompt_situation_and_metrics
    },
    "결론": {
        "keywords": ["결론"],
        "min_labels": 1,
        "max_paragraphs": 1,
        "prompt_builder": build_prompt_conclusion
    }
}

def match_section_config(title: str) -> Optional[Dict[str, Any]]:
    """섹션 제목과 config 매칭"""
    for key, config in NARRATIVE_SECTION_CONFIG.items():
        if any(kw in title for kw in config["keywords"]):
            return config
    return None

# ──────────────────────────────────────────────────────────────────────────────
# 4. 헬퍼 함수들
# ──────────────────────────────────────────────────────────────────────────────

def group_sections_with_children(ast: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    평면 AST를 섹션 단위로 그룹핑
    
    Returns:
        [{"title": "...", "title_node": {...}, "children": [...], "title_index": int}, ...]
    """
    sections = []
    current_section = None
    
    for idx, node in enumerate(ast.get("sections", [])):
        kind = node.get("kind", "")
        
        # 섹션 제목 감지
        if kind in ("section_title", "subsection_title"):
            if current_section:
                sections.append(current_section)
            
            # 섹션 제목에서 번호 제거 (예: "2. 추진 배경 및 목적" → "추진 배경 및 목적")
            title_text = node.get("text", "")
            title_cleaned = re.sub(r'^[가-힣\d]+[\.\)]\s+', '', title_text).strip()
            
            current_section = {
                "title": title_cleaned,
                "title_node": node,
                "title_index": idx,
                "children": [],
                "child_indices": [],
                "level": node.get("level", 1)
            }
        elif current_section:
            # 같은 level이거나 더 깊은 level의 노드는 현재 섹션의 children
            node_level = node.get("level", 1)
            if node_level >= current_section["level"]:
                current_section["children"].append(node)
                current_section["child_indices"].append(idx)
            else:
                # 더 상위 level이면 섹션 종료
                sections.append(current_section)
                current_section = None
    
    if current_section:
        sections.append(current_section)
    
    return sections

def collect_labeled_block(section: Dict[str, Any], labels: Optional[List[str]] = None) -> str:
    """
    섹션의 labeled 노드들을 텍스트 블록으로 수집
    
    Args:
        section: {"title": "...", "children": [...]}
        labels: 특정 라벨만 수집 (None이면 모든 labeled 노드)
    
    Returns:
        "라벨1: 내용1\n라벨2: 내용2" 형식의 문자열
    """
    blocks = []
    for child in section.get("children", []):
        if child.get("kind") == "labeled":
            label = child.get("label", "")
            text = child.get("text", "")
            
            if labels is None or label in labels:
                blocks.append(f"{label}: {text}")
    
    return "\n".join(blocks) if blocks else ""

def collect_all_child_text(section: Dict[str, Any]) -> str:
    """섹션의 모든 children 텍스트 수집"""
    texts = []
    for child in section.get("children", []):
        kind = child.get("kind", "")
        if kind == "labeled":
            label = child.get("label", "")
            text = child.get("text", "")
            texts.append(f"{label}: {text}")
        elif kind == "body":
            texts.append(child.get("text", ""))
        elif kind == "bullet_item":
            texts.append(f"- {child.get('text', '')}")
    return "\n".join(texts)

# ──────────────────────────────────────────────────────────────────────────────
# 5. LLM 호출 함수
# ──────────────────────────────────────────────────────────────────────────────

def call_narrative_llm(system_prompt: str, user_prompt: str) -> Optional[str]:
    """
    서술형 변환용 LLM 호출 (기존 generate_fix와 분리)
    """
    GMS_URL = os.getenv("GMS_URL", "https://gms.ssafy.io/gmsapi/api.openai.com/v1/chat/completions")
    GMS_KEY = os.getenv("GMS_KEY")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    
    if not GMS_KEY:
        print("[Narrative LLM] GMS_KEY가 없습니다.")
        return None
    
    try:
        r = requests.post(
            GMS_URL,
            headers={"Authorization": f"Bearer {GMS_KEY}", "Content-Type": "application/json"},
            json={
                "model": model,
                "temperature": 0.3,  # 서술형 변환은 약간의 창의성 허용
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "max_tokens": 2000,  # 서술형 문단은 더 길 수 있음
            },
            timeout=(10, 180),
        )
        if r.status_code != 200:
            print(f"[Narrative LLM] HTTP {r.status_code}: {r.text[:200]}")
            return None
        
        data = r.json()
        result = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
        return result if result else None
    except Exception as e:
        print(f"[Narrative LLM] ERROR: {e}")
        return None

# ──────────────────────────────────────────────────────────────────────────────
# 6. AST 변환 함수
# ──────────────────────────────────────────────────────────────────────────────

def replace_labeled_with_body(ast: Dict[str, Any], section_info: Dict[str, Any], 
                               new_body_text: str):
    """
    AST에서 labeled 노드들을 body 노드 하나로 교체
    
    Args:
        ast: {"sections": [...]}
        section_info: {"title_index": int, "child_indices": [int, ...], "children": [...]}
        new_body_text: 새로운 서술형 본문
    """
    sections = ast.get("sections", [])
    child_indices = section_info.get("child_indices", [])
    children = section_info.get("children", [])
    
    # labeled 노드의 인덱스만 필터링
    labeled_indices = []
    for idx in child_indices:
        if idx < len(sections) and sections[idx].get("kind") == "labeled":
            labeled_indices.append(idx)
    
    if not labeled_indices:
        print(f"[Narrative] replace_labeled_with_body: labeled 노드를 찾을 수 없음")
        return
    
    # 첫 번째 labeled 노드 위치 찾기
    first_idx = labeled_indices[0]
    
    # 새로운 body 노드 생성
    first_labeled = sections[first_idx]
    new_body = {
        "type": "paragraph",
        "kind": "body",
        "text": new_body_text,
        "level": first_labeled.get("level", 1),
        "index": first_labeled.get("index", 0),
        "locked": True,
        "needs_classification": False
    }
    
    # 역순으로 제거 (인덱스 변경 방지)
    for idx in sorted(labeled_indices, reverse=True):
        if idx < len(sections):
            sections.pop(idx)
    
    # 첫 번째 위치에 새 body 노드 삽입
    # 인덱스가 변경되었으므로 다시 계산
    insert_idx = min(first_idx, len(sections))
    sections.insert(insert_idx, new_body)
    
    # 나머지 노드들의 index 재조정
    for i, node in enumerate(sections):
        node["index"] = i

# ──────────────────────────────────────────────────────────────────────────────
# 7. 메인 변환 함수
# ──────────────────────────────────────────────────────────────────────────────

def apply_narrative_transforms(ast: Dict[str, Any]) -> Dict[str, Any]:
    """
    서술형 변환 적용 (에러 처리 포함)
    
    Args:
        ast: {"sections": [...]} 형식의 AST
    
    Returns:
        변환된 AST
    """
    grouped = group_sections_with_children(ast)
    transformed_count = 0
    error_count = 0
    
    for section in grouped:
        title = section.get("title", "")
        config = match_section_config(title)
        
        if not config:
            continue
        
        try:
            # labeled 블록 수집
            if "target_labels" in config:
                # 특정 라벨만 수집 (3번 섹션의 특정 블록)
                text_block = collect_labeled_block(section, labels=config["target_labels"])
            else:
                # 모든 labeled 노드 수집
                text_block = collect_labeled_block(section)
            
            if not text_block or len(text_block.strip()) < 10:
                print(f"[Narrative] 섹션 '{title}': labeled 블록이 없거나 너무 짧음, 스킵")
                continue
            
            # 최소 라벨 개수 체크
            labeled_count = len([c for c in section.get("children", []) if c.get("kind") == "labeled"])
            if "min_labels" in config and labeled_count < config["min_labels"]:
                print(f"[Narrative] 섹션 '{title}': labeled 노드가 {labeled_count}개로 부족 (최소 {config['min_labels']}개 필요), 스킵")
                continue
            
            # 프롬프트 생성
            prompt_builder = config["prompt_builder"]
            user_prompt = prompt_builder(text_block)
            
            # LLM 호출
            print(f"[Narrative] 섹션 '{title}': LLM 호출 중...")
            new_para = call_narrative_llm(NARRATIVE_SYSTEM_PROMPT, user_prompt)
            
            if not new_para or len(new_para.strip()) < 10:
                print(f"[Narrative] 섹션 '{title}': LLM 응답이 비어있음, 원본 유지")
                continue
            
            # AST에 반영
            replace_labeled_with_body(ast, section, new_para)
            transformed_count += 1
            print(f"[Narrative] 섹션 '{title}': 변환 완료 ({len(new_para)}자)")
            
        except Exception as e:
            error_count += 1
            print(f"[Narrative] 섹션 '{title}': 변환 실패 - {e}, 원본 유지")
            import traceback
            traceback.print_exc()
    
    print(f"[Narrative] 변환 완료: {transformed_count}개 성공, {error_count}개 실패")
    return ast

# ──────────────────────────────────────────────────────────────────────────────
# 8. 테스트 모드 함수
# ──────────────────────────────────────────────────────────────────────────────

def dump_narrative_test(ast_before: Dict[str, Any], ast_after: Dict[str, Any], 
                       path: str = "output-local/narrative_test.txt"):
    """
    Before/After 비교 파일 생성
    """
    grouped_before = group_sections_with_children(ast_before)
    grouped_after = group_sections_with_children(ast_after)
    
    lines = []
    lines.append("=" * 80)
    lines.append("서술형 변환 테스트 결과")
    lines.append("=" * 80)
    lines.append("")
    
    for before_sec, after_sec in zip(grouped_before, grouped_after):
        title = before_sec.get("title", "")
        
        # 원문 수집
        before_text = collect_all_child_text(before_sec)
        
        # 변환 후 수집
        after_text = collect_all_child_text(after_sec)
        
        # 변경 사항이 없으면 스킵
        if before_text.strip() == after_text.strip():
            continue
        
        lines.append(f"## {title}")
        lines.append("")
        lines.append("### [원문]")
        lines.append(before_text)
        lines.append("")
        lines.append("### [변환 후]")
        lines.append(after_text)
        lines.append("")
        lines.append("-" * 80)
        lines.append("")
    
    # 디렉토리 생성
    os.makedirs(os.path.dirname(path), exist_ok=True)
    
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    
    print(f"[Narrative Test] 결과 저장: {path}")

