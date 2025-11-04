import requests, json, re
from retriever.retriever import Retriever

GMS_URL = os.getenv("GMS_URL", "https://gms.ssafy.io/gmsapi/api.openai.com/v1/chat/completions").strip()
_raw_key = os.getenv("GMS_KEY", "").strip()
GMS_KEY = _raw_key if _raw_key.startswith("sk-") else (f"sk-{_raw_key}" if _raw_key else "")

retriever = Retriever()

def split_paragraphs(text):
    parts = re.split(r"\n\s*\n", text.strip())
    return [p.strip() for p in parts if p.strip()]

def ask_llm_with_rules(paragraph: str):
    hits = retriever.search(paragraph, k=5)
    context = "\n".join([f"- {h['text']}" for h in hits])

    messages = [
        {
            "role": "system",
            "content": (
                "너는 공문/보고서 스타일 검사기다. 아래 규칙만 근거로 삼아.\n"
                "반드시 아래 JSON 형식으로만 답해.\n"
                '{ "result": "OK|VIOLATION", "rule": "...", "suggestion": "...", "reason": "..." }'
            )
        },
        {
            "role": "user",
            "content": f"[규칙]\n{context}\n\n[검사할 문단]\n{paragraph}"
        }
    ]

    r = requests.post(
        GMS_URL,
        headers={"Authorization": f"Bearer {GMS_KEY}", "Content-Type": "application/json"},
        json={"model": "gpt-5", "messages": messages, "max_completion_tokens": 512}
    )
    data = r.json()
    return data["choices"][0]["message"]["content"]

if __name__ == "__main__":
    sample = """
    우리 회사는 한국무역협회와 함께 하는 무역진흥사업을 추진하고 있습니다.
    한국무역협회(이하 협회)는 ~~~
    """
    paras = split_paragraphs(sample)
    for i, p in enumerate(paras, 1):
        res = ask_llm_with_rules(p)
        print(f"[단락 {i}]")
        print(res)
        print()
