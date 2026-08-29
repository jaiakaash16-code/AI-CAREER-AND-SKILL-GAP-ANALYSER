"""Local-first PDF knowledge base with persistent provenance and grounded retrieval."""

from __future__ import annotations

import hashlib
from io import BytesIO
import json
import logging
import math
import os
import re
import shutil
import sqlite3
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Generator, Iterable, List, Optional

from pypdf import PdfReader

from .config import settings

LOGGER = logging.getLogger(__name__)
_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./+-]*")


class KnowledgeBase:
    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self.data_dir = Path(data_dir or settings.data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir = self.data_dir / "documents"
        self.upload_dir.mkdir(exist_ok=True)
        self.db_path = self.data_dir / "knowledge_base.sqlite3"
        self._initialize()

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    document_id TEXT PRIMARY KEY, filename TEXT NOT NULL, file_hash TEXT UNIQUE NOT NULL,
                    file_size INTEGER NOT NULL, page_count INTEGER DEFAULT 0, upload_time TEXT NOT NULL,
                    processing_status TEXT NOT NULL, processing_progress INTEGER DEFAULT 0,
                    processing_error TEXT, title TEXT, author TEXT, creation_date TEXT, modified_date TEXT,
                    language TEXT DEFAULT 'unknown', content_type TEXT DEFAULT 'unknown', chunk_count INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS pages (
                    document_id TEXT NOT NULL, page INTEGER NOT NULL, text TEXT NOT NULL, content_type TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}', PRIMARY KEY(document_id, page),
                    FOREIGN KEY(document_id) REFERENCES documents(document_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY, document_id TEXT NOT NULL, page_start INTEGER NOT NULL,
                    page_end INTEGER NOT NULL, section TEXT, content_type TEXT NOT NULL, text TEXT NOT NULL,
                    token_count INTEGER NOT NULL, terms_json TEXT NOT NULL, embedding_json TEXT,
                    FOREIGN KEY(document_id) REFERENCES documents(document_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks(document_id);
                """
            )

    @staticmethod
    def _safe_filename(filename: str) -> str:
        clean = Path(filename or "document.pdf").name
        clean = re.sub(r"[^A-Za-z0-9._ -]", "_", clean).strip(" .")
        return clean if clean.lower().endswith(".pdf") else f"{clean or 'document'}.pdf"

    @staticmethod
    def _hash(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()

    def add_document(self, filename: str, content: bytes) -> Dict[str, Any]:
        if len(content) > settings.max_file_size_mb * 1024 * 1024:
            raise ValueError(f"PDF exceeds the {settings.max_file_size_mb} MB limit")
        signatures = {
            b"\xff\xd8\xff": "JPEG image",
            b"\x89PNG": "PNG image",
            b"GIF8": "GIF image",
            b"PK\x03\x04": "ZIP archive",
        }
        for signature, file_type in signatures.items():
            if content.startswith(signature):
                raise ValueError(f"This file is a {file_type}, not a PDF. Export or save it as a PDF first.")
        try:
            reader = PdfReader(BytesIO(content), strict=False)
            if not reader.pages:
                raise ValueError("PDF contains no pages")
        except Exception as error:
            raise ValueError("Uploaded content is not a valid PDF") from error
        safe_name = self._safe_filename(filename)
        temp_path = self.data_dir / f".upload-{uuid.uuid4().hex}.pdf"
        temp_path.write_bytes(content)
        try:
            file_hash = self._hash(temp_path)
            with self._connect() as db:
                existing = db.execute("SELECT * FROM documents WHERE file_hash = ?", (file_hash,)).fetchone()
                if existing:
                    return dict(existing)
                document_id = uuid.uuid4().hex
                db.execute(
                    "INSERT INTO documents(document_id, filename, file_hash, file_size, upload_time, processing_status) VALUES(?,?,?,?,?,?)",
                    (document_id, safe_name, file_hash, len(content), datetime.now(timezone.utc).isoformat(), "queued"),
                )
            destination = self.upload_dir / f"{document_id}.pdf"
            shutil.move(str(temp_path), destination)
            return self.get_document(document_id)
        finally:
            temp_path.unlink(missing_ok=True)

    def process_document(self, document_id: str) -> Dict[str, Any]:
        document = self.get_document(document_id)
        if not document:
            raise KeyError("Document not found")
        path = self.upload_dir / f"{document_id}.pdf"
        try:
            self._update_status(document_id, "extracting", 25, None)
            reader = PdfReader(str(path), strict=False)
            metadata = reader.metadata or {}
            pages = []
            for number, page in enumerate(reader.pages, start=1):
                text = (page.extract_text() or "").strip()
                content_type = "table" if self._extract_tables(text) else ("text" if len(_WORD_RE.findall(text)) >= 8 else "scanned")
                if content_type == "scanned" and settings.ocr_enabled:
                    text = self._ocr_page(path, number, text)
                    content_type = "ocr" if text else "scanned"
                pages.append((number, text, content_type))
            self._update_status(document_id, "chunking", 65, None)
            chunks = self._chunk_pages(document_id, pages)
            self._update_status(document_id, "indexing", 90, None)
            with self._connect() as db:
                db.execute("DELETE FROM pages WHERE document_id = ?", (document_id,))
                db.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
                for page, text, content_type in pages:
                    db.execute("INSERT INTO pages VALUES(?,?,?,?,?)", (document_id, page, text, content_type, json.dumps({"tables": self._extract_tables(text)})))
                for chunk in chunks:
                    db.execute(
                        "INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (chunk["chunk_id"], document_id, chunk["page_start"], chunk["page_end"], chunk["section"], chunk["content_type"], chunk["text"], chunk["token_count"], json.dumps(chunk["terms"]), None),
                    )
                self._refresh_vectors(db)
                db.execute(
                    "UPDATE documents SET page_count=?, chunk_count=?, title=?, author=?, creation_date=?, modified_date=?, content_type=?, processing_status='ready', processing_progress=100, processing_error=NULL WHERE document_id=?",
                    (len(pages), len(chunks), str(metadata.get("/Title") or ""), str(metadata.get("/Author") or ""), str(metadata.get("/CreationDate") or ""), str(metadata.get("/ModDate") or ""), self._classify(pages), document_id),
                )
            return self.get_document(document_id)
        except Exception as error:
            LOGGER.exception("PDF processing failed for %s", document_id)
            self._update_status(document_id, "failed", 0, str(error))
            raise

    @staticmethod
    def _ocr_page(path: Path, page_number: int, existing: str) -> str:
        try:
            import fitz  # type: ignore
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore
            tesseract_path = settings.tesseract_cmd or os.getenv("TESSERACT_CMD") or shutil.which("tesseract")
            if tesseract_path:
                pytesseract.pytesseract.tesseract_cmd = tesseract_path
            document = fitz.open(path)
            pixmap = document[page_number - 1].get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
            image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
            return pytesseract.image_to_string(image).strip()
        except ImportError:
            return existing
        except Exception:
            LOGGER.warning("OCR failed for page %s", page_number, exc_info=True)
            return existing

    @staticmethod
    def _classify(pages: List[tuple]) -> str:
        text_pages = sum(bool(text) for _, text, _ in pages)
        scanned_pages = sum(kind == "scanned" for _, _, kind in pages)
        if scanned_pages and text_pages:
            return "mixed"
        if scanned_pages == len(pages):
            return "scanned"
        return "text"

    @staticmethod
    def _extract_tables(text: str) -> List[Dict[str, Any]]:
        rows = []
        for line in text.splitlines():
            if line.count("|") >= 2:
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                if any(cells):
                    rows.append(cells)
        if len(rows) < 2:
            return []
        headers = rows[0]
        data_rows = rows[1:]
        if all(set(cell) <= {"-", ":", " "} for cell in data_rows[0]):
            data_rows = data_rows[1:]
        return [{"headers": headers, "rows": data_rows, "page_text": " | ".join(headers) + "\n" + "\n".join(" | ".join(row) for row in data_rows)}]

    @staticmethod
    def _chunk_pages(document_id: str, pages: List[tuple]) -> List[Dict[str, Any]]:
        chunks = []
        for page, text, content_type in pages:
            paragraphs = [part.strip() for part in re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-Z])", text) if part.strip()]
            if not paragraphs and text:
                paragraphs = [text]
            current: List[str] = []
            for paragraph in paragraphs:
                if current and len(_WORD_RE.findall(" ".join(current + [paragraph]))) > settings.chunk_size:
                    chunks.append(KnowledgeBase._make_chunk(document_id, page, page, current, content_type))
                    current = current[-1:] if settings.chunk_overlap else []
                current.append(paragraph)
            if current:
                chunks.append(KnowledgeBase._make_chunk(document_id, page, page, current, content_type))
        return chunks

    @staticmethod
    def _make_chunk(document_id: str, page_start: int, page_end: int, parts: List[str], content_type: str) -> Dict[str, Any]:
        text = "\n\n".join(parts).strip()
        heading = next((line.strip() for line in parts[0].splitlines() if 2 <= len(line.split()) <= 12 and not line.endswith(".")), "")
        return {"chunk_id": uuid.uuid4().hex, "document_id": document_id, "page_start": page_start, "page_end": page_end, "section": heading, "content_type": content_type, "text": text, "token_count": len(_WORD_RE.findall(text)), "terms": [term.lower() for term in _WORD_RE.findall(text)]}

    def _update_status(self, document_id: str, status: str, progress: int, error: Optional[str]) -> None:
        with self._connect() as db:
            db.execute("UPDATE documents SET processing_status=?, processing_progress=?, processing_error=? WHERE document_id=?", (status, progress, error, document_id))

    def get_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as db:
            row = db.execute("SELECT * FROM documents WHERE document_id = ?", (document_id,)).fetchone()
            return dict(row) if row else None

    def list_documents(self) -> List[Dict[str, Any]]:
        with self._connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM documents ORDER BY upload_time DESC")]

    def delete_document(self, document_id: str) -> bool:
        with self._connect() as db:
            cursor = db.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))
        (self.upload_dir / f"{document_id}.pdf").unlink(missing_ok=True)
        return cursor.rowcount > 0

    def search(self, query: str, document_ids: Optional[List[str]] = None, limit: int = 10) -> List[Dict[str, Any]]:
        query_terms = {term.lower() for term in _WORD_RE.findall(query)}
        placeholders = ""
        parameters: List[Any] = []
        if document_ids:
            placeholders = f" AND document_id IN ({','.join('?' for _ in document_ids)})"
            parameters.extend(document_ids)
        with self._connect() as db:
            rows = db.execute(f"SELECT * FROM chunks WHERE 1=1{placeholders}", parameters).fetchall()
            all_chunks = db.execute("SELECT terms_json FROM chunks").fetchall()
            full_vocabulary = sorted({term for row in all_chunks for term in json.loads(row["terms_json"])})
        query_counts = Counter(term.lower() for term in _WORD_RE.findall(query))
        query_vector = self._tfidf(query_counts, full_vocabulary, len(rows), rows)
        scored = []
        for row in rows:
            terms = set(json.loads(row["terms_json"]))
            lexical = len(query_terms & terms) / max(1, len(query_terms))
            phrase = 0.25 if query.lower() in row["text"].lower() else 0
            vector = json.loads(row["embedding_json"] or "[]")
            cosine = sum(left * right for left, right in zip(query_vector, vector))
            score = (0.65 * cosine) + (0.35 * lexical) + phrase
            if score > 0:
                scored.append({"chunk_id": row["chunk_id"], "document_id": row["document_id"], "page_start": row["page_start"], "page_end": row["page_end"], "section": row["section"], "content_type": row["content_type"], "text": row["text"], "score": round(score, 4)})
        return sorted(scored, key=lambda item: item["score"], reverse=True)[:limit]

    @staticmethod
    def _tfidf(counts: Counter, vocabulary: List[str], document_count: int, rows: Iterable[sqlite3.Row]) -> List[float]:
        rows = list(rows)
        values = []
        for term in vocabulary:
            document_frequency = sum(term in set(json.loads(row["terms_json"])) for row in rows)
            inverse_frequency = math.log((1 + document_count) / (1 + document_frequency)) + 1
            values.append(float(counts.get(term, 0)) * inverse_frequency)
        magnitude = math.sqrt(sum(value * value for value in values)) or 1.0
        return [value / magnitude for value in values]

    def _refresh_vectors(self, db: sqlite3.Connection) -> None:
        rows = db.execute("SELECT chunk_id, terms_json FROM chunks").fetchall()
        vocabulary = sorted({term for row in rows for term in json.loads(row["terms_json"])})
        for row in rows:
            vector = self._tfidf(Counter(json.loads(row["terms_json"])), vocabulary, len(rows), rows)
            db.execute("UPDATE chunks SET embedding_json=? WHERE chunk_id=?", (json.dumps(vector), row["chunk_id"]))

    def answer(self, query: str, document_ids: Optional[List[str]] = None, limit: int = 5) -> Dict[str, Any]:
        results = self.search(query, document_ids, limit)
        if not results:
            return {"answer": "I couldn't find enough information in the uploaded documents to answer that reliably.", "citations": [], "sources": []}
        query_terms = {term.lower() for term in _WORD_RE.findall(query)}
        sentences = []
        citations = []
        for result in results:
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", result["text"]):
                if query_terms & {term.lower() for term in _WORD_RE.findall(sentence)}:
                    sentences.append(sentence.strip())
                    citations.append({"document_id": result["document_id"], "page": result["page_start"], "section": result["section"], "chunk_id": result["chunk_id"]})
                    break
        answer = " ".join(sentences[:limit]) or results[0]["text"]
        return {"answer": answer, "citations": citations[:limit], "sources": results}

    def health(self) -> Dict[str, Any]:
        with self._connect() as db:
            db.execute("SELECT 1").fetchone()
        return {"status": "ok", "database": str(self.db_path), "documents": len(self.list_documents())}
