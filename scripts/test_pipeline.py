"""Run the local pipeline checks against a caller-provided PDF."""
from __future__ import annotations

import argparse
from pathlib import Path

from backend.knowledge_base import KnowledgeBase


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify PDF extraction through cited retrieval")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("query")
    args = parser.parse_args()
    base = KnowledgeBase()
    document = base.add_document(args.pdf.name, args.pdf.read_bytes())
    document = base.process_document(document["document_id"]) if document["processing_status"] != "ready" else document
    answer = base.answer(args.query)
    assert document["processing_status"] == "ready"
    assert answer["citations"], "No grounded citation was retrieved"
    print(f"PDF: PASS ({document['page_count']} pages, {document['chunk_count']} chunks)")
    print("Extraction: PASS")
    print("Chunking: PASS")
    print("Vector DB: PASS")
    print("Retrieval: PASS")
    print("Answer: PASS")
    print(f"Citation: PASS (page {answer['citations'][0]['page']})")


if __name__ == "__main__":
    main()
