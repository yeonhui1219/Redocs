# /workspace/ai-doc-checker/retriever/build_index.py
import os, json, uuid
from pathlib import Path

from retriever import Retriever, chunk_text

# ▷ RAG에 넣지 않을 섹션 prefix
# 주의: coerce_to_indexable_rules()로 변환된 규칙은 모두 인덱싱 대상
# 원본 섹션 리스트 형식에서만 제외 적용
# 기술적 세부사항만 제외하고, 실제 규칙 내용은 모두 인덱싱
SKIP_PREFIXES = (
    "numbering-tab_unit_definition",  # 기술적 세부사항
    "numbering-indent_unit_rule-char_width_ta",  # 기술적 세부사항
    "numbering-line_spacing_between_items",  # 기술적 세부사항 (실제 규칙은 포함)
)

# ▷ 규칙 폴더
# RULE_DIR = Path("/workspace/ai-doc-checker/data/rules")
# RULE_DIR.mkdir(parents=True, exist_ok=True)

BASE_DIR = Path(os.getenv("AIDC_HOME", Path(__file__).resolve().parents[1]))

# 규칙 폴더: 우선순위 (환경변수 RULE_DIR) > BASE_DIR/data/rules
# main.py가 WS_RULE_DIR에 규칙을 써두기 때문에, RULE_DIR을 env로 넘기면 거기를 바로 씁니다.
RULE_DIR = Path(os.getenv("RULE_DIR", BASE_DIR / "data" / "rules"))
RULE_DIR.mkdir(parents=True, exist_ok=True)

def should_index_section(section: str | None) -> bool:
    if not section:
        return True
    s = section.strip().lower()
    return not any(s.startswith(p) for p in SKIP_PREFIXES)

def iter_items_from_file(fpath: Path):
    """rules.json 형식이 list 또는 dict 모두 수용해서 (title, section, content) 튜플을 yield"""
    try:
        data = json.loads(fpath.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"⚠️  JSON 로드 실패: {fpath} -> {e}")
        return

    # list형 (권장)
    if isinstance(data, list):
        for it in data:
            if not isinstance(it, dict):
                continue
            title = it.get("title")
            section = it.get("section")
            content = it.get("content") or ""
            if content.strip() and should_index_section(section):
                yield title, section, content
        return

    # dict형 (fallback)
    if isinstance(data, dict):
                # 1) 우리가 만든 래핑 포맷: {"system_prompt": "...", "rules": [ {...}, ... ]}
        rules = data.get("rules")
        if isinstance(rules, list):
            for it in rules:
                if not isinstance(it, dict):
                    continue
                title = it.get("title")
                section = it.get("section")
                content = it.get("content") or ""
                if content.strip() and should_index_section(section):
                    yield title, section, content
            return
        # 2) 일반 단일 문서 포맷: {"title": "...", "section": "...", "content": "..."}
        title = data.get("title")
        section = data.get("section")
        content = data.get("content") or ""
        if content.strip() and should_index_section(section):
            yield title, section, content
        return

    # 그 외 타입은 무시
    return

def main():
    ret = Retriever()
    docs = []
    file_count = 0

    for fname in os.listdir(RULE_DIR):
        if not fname.endswith(".json"):
            continue
        fpath = RULE_DIR / fname
        added = 0
        for title, section, content in iter_items_from_file(fpath):
            # 문단을 chunk로 나눠 upsert 준비
            chunks = chunk_text(content, size=400, overlap=80)
            for idx, ch in enumerate(chunks):
                docs.append({
                    "id": f"{fname}-{idx}-{uuid.uuid4().hex[:6]}",
                    "text": ch,
                    "meta": {
                        "file": fname,
                        "title": title,
                        "section": section,
                        "chunk": idx,
                    }
                })
            added += 1
        if added:
            file_count += 1
            print(f"• {fname}: {added} rule(s) queued")

    if docs:
        ret.upsert(docs)
        print(f"\n✅ Indexed {len(docs)} chunks from {file_count} file(s).")
        print(f"   (skip prefixes: {', '.join(SKIP_PREFIXES)})")
    else:
        print(f"⚠️ No indexable docs found in {RULE_DIR}")

if __name__ == "__main__":
    main()
