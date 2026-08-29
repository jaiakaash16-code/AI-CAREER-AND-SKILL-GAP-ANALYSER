"""Verify the local persisted vector subsystem without a paid API."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from backend.knowledge_base import KnowledgeBase


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        base = KnowledgeBase(Path(directory))
        with base._connect() as db:
            db.execute("INSERT INTO documents(document_id, filename, file_hash, file_size, upload_time, processing_status) VALUES(?,?,?,?,?,?)", ("verification", "verification.pdf", "verification-hash", 1, "now", "ready"))
            db.execute("INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?,?,?)", ("verification-chunk", "verification", 1, 1, "Verification", "text", "vector verification temperature", 3, json.dumps(["vector", "verification", "temperature"]), None))
            base._refresh_vectors(db)
            vector = json.loads(db.execute("SELECT embedding_json FROM chunks").fetchone()[0])
        assert vector and all(isinstance(value, float) for value in vector)
        result = base.search("temperature", limit=1)
        assert result and result[0]["chunk_id"] == "verification-chunk"
        print("Embedding model: local TF-IDF vectorizer")
        print(f"Dimensions: {len(vector)}")
        print("Embedding generation: PASS")
        print("Vector database: PASS")
        print("Similarity search: PASS")
        print("Embedding subsystem is ready.")


if __name__ == "__main__":
    main()
