# /workspace/ai-doc-checker/convert_rules.py
import json
from pathlib import Path

# 1) 원본 후보 경로 둘 다 체크
CANDIDATES = [
    Path("/workspace/S13P31E109/ai-doc-checker/data/rules_public_full.json"),
    Path("/workspace/S13P31E109/ai-doc-checker/data/rules/rules_public_full.json"),
]

SRC = None
for c in CANDIDATES:
    if c.exists():
        SRC = c
        break

if SRC is None:
    raise FileNotFoundError(
        "원본 규칙 파일을 찾지 못했습니다.\n"
        "아래 둘 중 하나에 파일을 놓아주세요.\n"
        "1) /workspace/ai-doc-checker/data/rules_public_full.json\n"
        "2) /workspace/ai-doc-checker/data/rules/rules_public_full.json\n"
    )

DST_RULES = Path("/workspace/ai-doc-checker/data/rules/rules.json")
NUMBERING_DIR = Path("/workspace/ai-doc-checker/data/numbering")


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
        if "description" in node and isinstance(node["description"], str):
            add_doc(docs, f"{name}-description", node["description"])
        for key, val in node.items():
            if key in ("metadata",):
                continue
            if key == "description":
                continue
            child = key if not name else f"{name}-{key}"
            flatten(docs, child, val)


def extract_numbering_schemas(data: dict):
    """
    numbering.schema_set 을 /data/numbering/*.json 으로 분리 저장.
    - list 형태: [{"org":"kdi", "levels":[...], ...}, ...]
    - dict 형태: {"kdi": {"levels":[...], ...}, "default": {...}}
    둘 다 지원.
    """
    NUMBERING_DIR.mkdir(parents=True, exist_ok=True)

    numbering = data.get("numbering")
    if not isinstance(numbering, dict):
        print("ℹ️ numbering 블록이 없어 번호체계를 추출하지 않았습니다.")
        return

    schema_set = numbering.get("schema_set")
    if schema_set is None:
        print("ℹ️ numbering.schema_set 이 없어 번호체계를 추출하지 않았습니다.")
        return

    created = 0

    # case 1) dict: {"kdi": {...}, "default": {...}}
    if isinstance(schema_set, dict):
        for org, schema in schema_set.items():
            if not isinstance(schema, dict):
                continue
            out = NUMBERING_DIR / f"{org}.json"
            out.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
            created += 1

    # case 2) list: [{"org": "kdi", ...}, {"org": "default", ...}]
    elif isinstance(schema_set, list):
        for item in schema_set:
            if not isinstance(item, dict):
                continue
            org = item.get("org") or item.get("name") or "default"
            schema = {k: v for k, v in item.items() if k not in ("org", "name")}
            out = NUMBERING_DIR / f"{org}.json"
            out.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
            created += 1

    else:
        print(f"⚠️ numbering.schema_set 타입 미지원: {type(schema_set)}")
        return

    print(f"✅ numbering.schema_set {created}개 → {NUMBERING_DIR} 생성 완료")


def main():
    data = json.loads(SRC.read_text(encoding="utf-8"))

    # 1) 평탄화하여 RAG 규칙 생성
    docs = []
    for top_key, top_val in data.items():
        if top_key == "metadata":
            continue
        flatten(docs, top_key, top_val)

        # --- run_auto_fix.py 호환: 리스트를 dict로 래핑해서 저장 ---
    rules_obj = {
        "system_prompt": "공문서 스타일 규칙을 일관되게 적용하고, 번호체계/표기/종결형을 점검·교정합니다.",
        "rules": docs
        # 필요 시 향후에 여기다 endings, numbering_schema 등을 병합해 넣을 수 있음
    }

    DST_RULES.parent.mkdir(parents=True, exist_ok=True)
    DST_RULES.write_text(json.dumps(rules_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ 변환 완료! {len(docs)}개 룰을 래핑하여 {DST_RULES} 에 저장했습니다.")
    print("   (형식: { system_prompt: str, rules: [ ... ] })")
    print("   예시 3개:")
    for d in docs[:3]:
        first_line = d["content"].splitlines()[0] if d["content"] else ""
        print("  -", d["section"])
        print("     ", first_line[:80])

    # 2) 기관별 번호체계 추출
    extract_numbering_schemas(data)


if __name__ == "__main__":
    main()
