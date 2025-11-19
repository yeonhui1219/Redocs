# /workspace/retriever/rag_search.py
from retriever import Retriever

if __name__ == "__main__":
    ret = Retriever()
    while True:
        q = input("질문(q to quit): ").strip()
        if q.lower() in ("q", "quit", "exit"):
            break
        hits = ret.search(q, k=5)
        print("=== 결과 ===")
        for h in hits:
            print(f"[{h['score']:.3f}] {h['text']}")
            if h["meta"]:
                print("  meta:", h["meta"])
        print()
