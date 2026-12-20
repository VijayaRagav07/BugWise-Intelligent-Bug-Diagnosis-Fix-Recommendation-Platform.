import json
from pathlib import Path
from typing import Any, Dict, List

PROCESSED_DIR = Path(__file__).resolve().parent.parent / "data" / "processed"
FAISS_INDEX_FILE = PROCESSED_DIR / "bug_chunks.faiss"
METADATA_FILE = PROCESSED_DIR / "bug_metadata.json"
GROWTH_LEDGER_FILE = PROCESSED_DIR / "kb_growth_records.jsonl"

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
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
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

    def load_growth_records(self) -> List[Dict[str, Any]]:
        if not GROWTH_LEDGER_FILE.exists():
            return []
        records: List[Dict[str, Any]] = []
        for line in GROWTH_LEDGER_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except Exception:
                continue
        return records

    def has_growth_hash(self, content_hash: str) -> bool:
        return any(r.get("content_hash") == content_hash for r in self.load_growth_records())

    def append_resolved_record(self, record: Dict[str, Any]) -> bool:
        """Appends a deduplicated resolved bug to the growth ledger and FAISS if available."""
        content_hash = record.get("content_hash", "")
        if content_hash and self.has_growth_hash(content_hash):
            return False

        with GROWTH_LEDGER_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

        faiss_appended = False
        if self.available and self.model is not None and self.index is not None:
            vec = self.model.encode(
                [record.get("content", "")],
                convert_to_numpy=True,
                normalize_embeddings=True,
            ).astype("float32")
            self.index.add(vec)
            self.metadata.append(record)
            faiss.write_index(self.index, str(FAISS_INDEX_FILE))
            METADATA_FILE.write_text(
                json.dumps(self.metadata, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            faiss_appended = True

        return faiss_appended

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        if self.available and self.model is not None and self.index is not None:
            q_vec = self.model.encode(
                [query], convert_to_numpy=True, normalize_embeddings=True
            ).astype("float32")
            scores, indices = self.index.search(q_vec, top_k)
            for score, idx in zip(scores[0], indices[0]):
                if 0 <= idx < len(self.metadata):
                    item = dict(self.metadata[idx])
                    item["similarity_score"] = round(float(score), 4)
                    results.append(item)

        q_tokens = set(query.lower().split())
        for rec in self.load_growth_records():
            hay = f"{rec.get('content', '')} {rec.get('component', '')}".lower()
            overlap = sum(1 for t in q_tokens if len(t) > 2 and t in hay)
            if overlap > 0:
                item = dict(rec)
                item["similarity_score"] = round(
                    min(0.99, 0.5 + overlap / max(len(q_tokens), 1)), 4
                )
                results.append(item)

        results.sort(key=lambda x: x.get("similarity_score", 0.0), reverse=True)
        return results[:top_k]