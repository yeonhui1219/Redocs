import requests, json, os
from retriever.retriever import Retriever

# === GMS 세팅 ===
GMS_URL = os.getenv("GMS_URL", "https://gms.ssafy.io/gmsapi/api.openai.com/v1/chat/completions").strip()
GMS_KEY = os.getenv("GMS_KEY", "").strip()

# === RAG용 Retriever 연결 ===
retriever = Retriever()

def check_chunk(chunk: str):
    # 1) 규칙 검색
    hits = retriever.search(chunk, k=5)
    context = "\n\n".join([f"- {h['text']}" for h in hits])

    # 2) LLM 메시지
    messages = [
        {
            "role": "system",
            "content": (
                "너는 공문서 스타일 검사기야.\n"
                "아래의 규칙만 참고해서 판단해.\n"
                "반드시 아래 JSON 형식 그대로 답해. 설명이나 다른 말 하지 마.\n\n"
                "예시 출력:\n"
                '{\"result\": \"VIOLATION\", \"rule\": \"회사명은 최초 1회 전체 명칭을 쓰고 이후 약칭을 쓴다.\", '
                '\"suggestion\": \"첫 문장에서만 전체 명칭을 쓰고 이후에는 약칭으로 표기하세요.\", '
                '\"reason\": \"같은 회사명을 반복 사용했기 때문.\"}\n\n'
                "만약 위반이 없으면 {\"result\": \"OK\"} 라고만 답해."
            ),
        },
        {
            "role": "user",
            "content": f"[규칙]\n{context}\n\n[검사할 문단]\n{chunk}",
        },
    ]

    # 3) GMS 호출
    resp = requests.post(
        GMS_URL,
        headers={
            "Authorization": f"Bearer {GMS_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "gpt-4o-mini", 
            "messages": messages,
            "max_completion_tokens": 512,  # reasoning 토큰 여유 줌
            "temperature": 0.0,  # 🔒 결정적 응답 고정
            "top_p": 1.0
        },
    )

    data = resp.json()
    print("🔍 raw response:", json.dumps(data, ensure_ascii=False, indent=2))

    # choices가 비어 있을 때 대비
    content = (
        data.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
    )
    
    try:
        while isinstance(content, str):
            content = json.loads(content)
        if isinstance(content, dict):
            # dict이면 보기 좋게 정렬된 문자열로 변환
            content = json.dumps(content, ensure_ascii=False, indent=2)
    except Exception:
        if isinstance(content, str):
            content = content.replace("\\n", "\n")

    return content


if __name__ == "__main__":
    while True:
        text = input("검사할 문단(q to quit): ")
        if text.lower() == "q":
            break

        out = check_chunk(text)
        print("=== 결과 ===")
        print(out)
