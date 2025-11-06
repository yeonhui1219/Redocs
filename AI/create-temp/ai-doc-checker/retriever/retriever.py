# /workspace/retriever/retriever.py
from sentence_transformers import SentenceTransformer
import chromadb, re, torch
from typing import List, Dict

HF_LOCAL_MODEL = (
    "/workspace/.cache/huggingface/hub/"
    "models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2/"
    "snapshots/86741b4e3f5cb7765a6000d3a3d55a0f6a6cb443d"
)

def normalize_text(s: str) -> str:
    s = s.replace("\u200b", "").replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{2,}", "\n", s)
    return s.strip()

def chunk_text(text: str, size=600, overlap=120) -> List[str]:
    text = normalize_text(text)
    chunks, start = [], 0
    while start < len(text):
        end = min(len(text), start + size)
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = end - overlap
    return chunks

class Retriever:
    def __init__(
        self,
        model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        persist_dir: str = "/workspace/index",
        collection: str = "rules",
        distance: str = "cosine",
    ):
        device = "cuda" if torch.cuda.is_available() else "cpu"

        # 1) 먼저 로컬로
        try:
            self.model = SentenceTransformer(HF_LOCAL_MODEL, device=device)
        except Exception:
            # 2) 안 되면 허깅페이스 이름으로
            self.model = SentenceTransformer(model_name, device=device)

        self.client = chromadb.PersistentClient(path=persist_dir)
        # cosine / l2 / ip
        self.col = self.client.get_or_create_collection(
            collection, metadata={"hnsw:space": distance}
        )

    def embed(self, texts: List[str]):
        return self.model.encode(
            texts,
            batch_size=64,
            convert_to_numpy=True,
            show_progress_bar=True,
        )

    def upsert(self, docs: List[Dict]):
        """
        docs: [{id, text, meta}]
        """
        embs = self.embed([d["text"] for d in docs])
        self.col.upsert(
            ids=[d["id"] for d in docs],
            documents=[d["text"] for d in docs],
            embeddings=embs,
            metadatas=[d.get("meta", {}) for d in docs],
        )

    def search(self, query: str, k=5):
        qv = self.embed([query])
        res = self.col.query(query_embeddings=qv, n_results=k)
        hits = []
        for i, t, dist, m in zip(
            res["ids"][0],
            res["documents"][0],
            res["distances"][0],
            res["metadatas"][0],
        ):
            score = 1.0 - float(dist)  # cosine은 작을수록 가까움
            hits.append({"id": i, "text": t, "score": score, "meta": m})
        return sorted(hits, key=lambda x: x["score"], reverse=True)
