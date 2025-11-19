import requests, json, os
from retriever.retriever import Retriever

# === GMS 세팅 ===
GMS_URL = os.getenv("GMS_URL", "https://gms.ssafy.io/gmsapi/api.openai.com/v1/chat/completions").strip()
GMS_KEY = os.getenv("GMS_KEY", "").strip()

# === RAG용 Retriever 연결 ===
retriever = Retriever()

def check_chunk(chunk: str):
    """단일 문단 검사 (하위 호환성 유지)"""
    results = check_chunks_batch([chunk])
    return results[0] if results else '{"result": "ERROR"}'

def check_chunks_batch(chunks: list[str]) -> list[str]:
    """
    여러 문단을 배치로 처리하여 GPT API 호출 횟수 최적화.
    각 문단별로 벡터 검색은 개별 수행하되, GPT 호출은 배치로 묶어서 처리.
    
    Args:
        chunks: 검사할 문단 리스트
    
    Returns:
        각 문단에 대한 JSON 응답 리스트
    """
    if not chunks:
        return []
    
    # 1) 각 문단별로 벡터 검색 수행 (정확도 유지)
    batch_items = []
    for chunk in chunks:
        hits = retriever.search(chunk, k=5)
        context = "\n\n".join([f"- {h['text']}" for h in hits])
        batch_items.append({
            "chunk": chunk,
            "context": context,
        })
    
    # 2) 배치로 묶어서 GPT 호출
    # 여러 문단을 하나의 프롬프트로 구성
    paragraphs_text = "\n\n".join([
        f"[문단 {i+1}]\n규칙:\n{item['context']}\n\n검사할 문단:\n{item['chunk']}"
        for i, item in enumerate(batch_items)
    ])
    
    system_prompt = (
        "너는 공문서 스타일 검사기야.\n"
        "아래의 규칙만 참고해서 판단해.\n"
        "반드시 아래 JSON 형식 그대로 답해. 설명이나 다른 말 하지 마.\n\n"
        "예시 출력:\n"
        '{\"result\": \"VIOLATION\", \"rule\": \"회사명은 최초 1회 전체 명칭을 쓰고 이후 약칭을 쓴다.\", '
        '\"suggestion\": \"첫 문장에서만 전체 명칭을 쓰고 이후에는 약칭으로 표기하세요.\", '
        '\"reason\": \"같은 회사명을 반복 사용했기 때문.\"}\n\n'
        "만약 위반이 없으면 {\"result\": \"OK\"} 라고만 답해.\n\n"
        "아래 여러 문단을 검사하되, 각 문단별로 JSON을 반환해야 합니다."
    )
    
    user_prompt = (
        f"아래 {len(chunks)}개의 문단을 각각 검사해주세요.\n\n"
        f"{paragraphs_text}\n\n"
        f"각 문단에 대해 아래 형식의 JSON 객체로 답해주세요 (results 키에 배열):\n"
        f'{{\n'
        f'  "results": [\n'
        f'    {{"paragraph": 1, "result": "OK"}},\n'
        f'    {{"paragraph": 2, "result": "VIOLATION", "rule": "...", "suggestion": "...", "reason": "..."}},\n'
        f'    ...\n'
        f'  ]\n'
        f'}}'
    )
    
    # 3) GMS 호출
    try:
        resp = requests.post(
            GMS_URL,
            headers={
                "Authorization": f"Bearer {GMS_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": "gpt-4o-mini", 
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "max_completion_tokens": 512 * len(chunks),  # 문단 수에 비례
                "response_format": {"type": "json_object"},
            },
            timeout=180,
        )
        
        if resp.status_code != 200:
            print(f"[RAG BATCH] HTTP {resp.status_code}: {resp.text[:200]}")
            # 실패 시 개별 호출로 폴백
            return [check_chunk_single(chunk, batch_items[i]["context"]) for i, chunk in enumerate(chunks)]
        
        data = resp.json()
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        
        # JSON 파싱
        try:
            result_data = json.loads(content)
            # results 키가 있는 경우 (배치 응답)
            if isinstance(result_data, dict) and "results" in result_data:
                results_list = result_data["results"]
                results = []
                for i, item in enumerate(results_list):
                    # paragraph 번호로 매핑 (1-based)
                    para_num = item.get("paragraph", i + 1)
                    if 1 <= para_num <= len(chunks):
                        # JSON 문자열로 변환
                        results.append(json.dumps(item, ensure_ascii=False))
                    else:
                        # 매핑 실패 시 기본값
                        results.append('{"result": "OK"}')
                # 결과가 부족하면 나머지는 OK로 채움
                while len(results) < len(chunks):
                    results.append('{"result": "OK"}')
                return results[:len(chunks)]
            # 배열 형식인 경우 (하위 호환성)
            elif isinstance(result_data, list):
                results = []
                for i, item in enumerate(result_data):
                    # paragraph 번호로 매핑
                    para_num = item.get("paragraph", i + 1)
                    if para_num <= len(chunks):
                        # JSON 문자열로 변환
                        results.append(json.dumps(item, ensure_ascii=False))
                    else:
                        # 매핑 실패 시 기본값
                        results.append('{"result": "OK"}')
                # 결과가 부족하면 나머지는 OK로 채움
                while len(results) < len(chunks):
                    results.append('{"result": "OK"}')
                return results[:len(chunks)]
            else:
                # 단일 객체인 경우 (배치가 1개인 경우)
                return [json.dumps(result_data, ensure_ascii=False)]
        except json.JSONDecodeError:
            print(f"[RAG BATCH] JSON 파싱 실패, 개별 호출로 폴백: {content[:200]}")
            # 실패 시 개별 호출로 폴백
            return [check_chunk_single(chunk, batch_items[i]["context"]) for i, chunk in enumerate(chunks)]
            
    except Exception as e:
        print(f"[RAG BATCH] 오류 발생, 개별 호출로 폴백: {e}")
        # 실패 시 개별 호출로 폴백
        return [check_chunk_single(chunk, batch_items[i]["context"]) for i, chunk in enumerate(chunks)]

def check_chunk_single(chunk: str, context: str = None) -> str:
    """단일 문단 검사 (내부 헬퍼 함수)"""
    if context is None:
        hits = retriever.search(chunk, k=5)
        context = "\n\n".join([f"- {h['text']}" for h in hits])
    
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

    resp = requests.post(
        GMS_URL,
        headers={
            "Authorization": f"Bearer {GMS_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "gpt-4o-mini", 
            "messages": messages,
            "max_completion_tokens": 512,
        },
        timeout=180,
    )

    data = resp.json()
    content = (
        data.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
    )
    return content if content else '{"result": "OK"}'


if __name__ == "__main__":
    while True:
        text = input("검사할 문단(q to quit): ")
        if text.lower() == "q":
            break

        out = check_chunk(text)
        print("=== 결과 ===")
        print(out)
