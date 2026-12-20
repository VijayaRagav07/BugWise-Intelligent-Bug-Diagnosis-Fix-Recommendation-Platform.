import json
from pathlib import Path

PROCESSED_DIR = Path(__file__).resolve().parent.parent / "data" / "processed"
FAISS_INDEX_FILE = PROCESSED_DIR / "bug_chunks.faiss"
METADATA_FILE = PROCESSED_DIR / "bug_metadata.json"

try:
    import faiss
    from sentence_transformers import SentenceTransformer

    _VECTOR_DEPS_AVAILABLE = True
except ImportError:
    faiss = None
    SentenceTransformer = None
    _VECTOR_DEPS_AVAILABLE = False


class DefectRetriever:
    def __init__(self):
        self.available = (
            _VECTOR_DEPS_AVAILABLE
            and FAISS_INDEX_FILE.exists()
            and METADATA_FILE.exists()
        )
        if not self.available:
            self.model = None
            self.index = None
            self.metadata = []
            return

        self.model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu")
        self.index = faiss.read_index(str(FAISS_INDEX_FILE))
        self.metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        if not self.available:
            return []
        q_vec = self.model.encode(
            [query], convert_to_numpy=True, normalize_embeddings=True
        ).astype("float32")
        scores, indices = self.index.search(q_vec, top_k)
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx != -1:
                item = dict(self.metadata[idx])
                item["similarity_score"] = round(float(score), 4)
                results.append(item)
        return results