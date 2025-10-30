# /workspace/retriever/build_index.py
import os, json, uuid
from retriever import Retriever, chunk_text

# 1) 규칙 json이 여기 있다고 가정
RULE_DIR = "/workspace/data/rules"
os.makedirs(RULE_DIR, exist_ok=True)

# 테스트용 더미 규칙 하나 만들기 (이미 있으면 안 만듦)
sample_path = os.path.join(RULE_DIR, "style_rules_sample.json")
if not os.path.exists(sample_path):
    sample_doc = {
        "title": "문서 스타일 규칙",
        "section": "표기",
        "content": """
        숫자는 한글과 아라비아숫자를 혼용하지 않는다.
        회사명은 최초 1회 전체 명칭을 쓰고 이후 약칭을 쓴다.
        온도, 체중, 나이 등 단위는 소문자로 통일한다.
        이탤릭, 볼드체는 과도하게 사용하지 않는다.
        """,
    }
    with open(sample_path, "w", encoding="utf-8") as f:
        json.dump(sample_doc, f, ensure_ascii=False, indent=2)

# 2) 임베딩 + 업서트
ret = Retriever()
docs = []

for fname in os.listdir(RULE_DIR):
    if not fname.endswith(".json"):
        continue
    fpath = os.path.join(RULE_DIR, fname)
    with open(fpath, "r", encoding="utf-8") as f:
        data = json.load(f)

    base_meta = {
        "file": fname,
        "title": data.get("title"),
        "section": data.get("section"),
    }

    # 규칙 본문을 chunk로 쪼개서 넣기
    text = data.get("content", "")
    chunks = chunk_text(text, size=400, overlap=80)
    for idx, ch in enumerate(chunks):
        docs.append(
            {
                "id": f"{fname}-{idx}-{uuid.uuid4().hex[:6]}",
                "text": ch,
                "meta": {**base_meta, "chunk": idx},
            }
        )

# DB에 업서트
if docs:
    ret.upsert(docs)
    print(f"✅ {len(docs)} docs indexed.")
else:
    print("⚠️ no docs to index.")
