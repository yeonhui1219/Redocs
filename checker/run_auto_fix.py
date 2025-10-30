import sys, os, re, json, requests
sys.path.append("/workspace")  # retriever 모듈 인식용

from retriever.rag_llm import check_chunk, GMS_KEY, GMS_URL  # 기존 검사기 재사용

# 1. 문단 나누기
def split_paragraphs(text: str):
    paras = re.split(r"\n\s*\n", text.strip())
    return [p.strip() for p in paras if p.strip()]

# 2. 수정안 생성 함수 (LLM 호출)
def generate_fix(original: str, rule: str, suggestion: str):
    if not rule or not suggestion:
        return original  # 수정 불필요 시 원문 유지

    messages = [
        {
            "role": "system",
            "content": (
                "너는 공문서 스타일 교정가야. "
                "사용자 문장을 아래 규칙에 맞게 고쳐줘. "
                "단, 내용 의미는 절대 바꾸지 말고 어투·표기만 수정해."
            ),
        },
        {
            "role": "user",
            "content": (
                f"[규칙]\n{rule}\n\n"
                f"[수정 지침]\n{suggestion}\n\n"
                f"[원문]\n{original}\n\n"
                "수정된 문장만 출력해."
            ),
        },
    ]

    resp = requests.post(
        GMS_URL,
        headers={
            "Authorization": f"Bearer {GMS_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "gpt-4o-mini",
            "messages": messages,
            "max_completion_tokens": 200,
        },
    )
    data = resp.json()
    return data.get("choices", [{}])[0].get("message", {}).get("content", original)

# 3. 문서 전체 검사 + 수정
def analyze_and_fix(text: str):
    results = []
    fixed_paragraphs = []

    for i, para in enumerate(split_paragraphs(text), 1):
        print(f"🔎 [{i}] 검사 중...")
        res = check_chunk(para)

        try:
            parsed = json.loads(res)
        except json.JSONDecodeError:
            parsed = {"result": "ERROR", "raw": res}

        parsed["paragraph_index"] = i
        parsed["original"] = para

        if parsed.get("result") == "VIOLATION":
            fix = generate_fix(para, parsed.get("rule"), parsed.get("suggestion"))
            parsed["fixed"] = fix
            fixed_paragraphs.append(fix)
        else:
            parsed["fixed"] = para
            fixed_paragraphs.append(para)

        results.append(parsed)

    # 검사결과 JSON 저장
    with open("공문_검사결과.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print("📘 검사결과 저장 완료: 공문_검사결과.json")

    # 수정본 텍스트 저장
    with open("공문_수정본.txt", "w", encoding="utf-8") as f:
        f.write("\n\n".join(fixed_paragraphs))
    print("✅ 수정본 저장 완료: 공문_수정본.txt")

if __name__ == "__main__":
    with open("/workspace/data/input.txt", encoding="utf-8") as f:
        doc = f.read()
    analyze_and_fix(doc)

