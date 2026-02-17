"""
RAG (Retrieval-Augmented Generation) Pipeline for SAR Narrative Generator.
Loads AML/SAR knowledge base documents, chunks them, creates embeddings,
stores in ChromaDB, and retrieves relevant context for LLM prompts.
"""
from __future__ import annotations

import os
import hashlib
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional

try:
    import chromadb
    from chromadb.config import Settings as ChromaSettings
    from sentence_transformers import SentenceTransformer
    RAG_DEPENDENCIES_AVAILABLE = True
except ImportError:
    RAG_DEPENDENCIES_AVAILABLE = False

from config import (
    RAG_ENABLED,
    RAG_KNOWLEDGE_BASE_DIR,
    RAG_CHROMA_PERSIST_DIR,
    RAG_COLLECTION_NAME,
    RAG_EMBEDDING_MODEL,
    RAG_CHUNK_SIZE,
    RAG_CHUNK_OVERLAP,
    RAG_TOP_K,
)

logger = logging.getLogger(__name__)

if not RAG_DEPENDENCIES_AVAILABLE:
    logger.warning(
        "RAG dependencies (chromadb, sentence-transformers) are not installed. "
        "RAG pipeline will be disabled. Install with: "
        "pip install chromadb sentence-transformers"
    )


# ---------------------------------------------------------------------------
# Text chunking
# ---------------------------------------------------------------------------

def _chunk_text(text: str, chunk_size: int = RAG_CHUNK_SIZE,
                overlap: int = RAG_CHUNK_OVERLAP) -> List[str]:
    """
    Split text into overlapping chunks, preferring to split at section
    boundaries (## headings, blank lines) when possible.
    """
    if not text.strip():
        return []

    # Split on markdown headings or double-newlines first
    sections: List[str] = []
    current: List[str] = []

    for line in text.split("\n"):
        if line.startswith("## ") and current:
            sections.append("\n".join(current))
            current = [line]
        else:
            current.append(line)
    if current:
        sections.append("\n".join(current))

    # Now create fixed-size chunks from sections
    chunks: List[str] = []
    for section in sections:
        if len(section) <= chunk_size:
            chunks.append(section.strip())
        else:
            # Slide a window over the section
            words = section.split()
            buf: List[str] = []
            buf_len = 0
            for word in words:
                if buf_len + len(word) + 1 > chunk_size and buf:
                    chunks.append(" ".join(buf).strip())
                    # Keep overlap words
                    overlap_words = int(overlap / (sum(len(w) for w in buf) / len(buf) + 1)) if buf else 0
                    buf = buf[-overlap_words:] if overlap_words else []
                    buf_len = sum(len(w) + 1 for w in buf)
                buf.append(word)
                buf_len += len(word) + 1
            if buf:
                chunks.append(" ".join(buf).strip())

    return [c for c in chunks if len(c) > 50]  # skip tiny fragments


def _file_hash(path: str) -> str:
    """Return MD5 hex digest of a file's contents."""
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8192), b""):
            h.update(block)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# RAG Pipeline
# ---------------------------------------------------------------------------

class RAGPipeline:
    """
    End-to-end RAG pipeline:
      1. Load markdown docs from knowledge_base/
      2. Chunk them
      3. Embed with sentence-transformers
      4. Store / query with ChromaDB
    """

    def __init__(self):
        self._embedder: Optional[SentenceTransformer] = None
        self._client: Optional[chromadb.ClientAPI] = None
        self._collection = None
        self._ready = False

    # -- lazy initialisation ------------------------------------------------

    @property
    def embedder(self) -> SentenceTransformer:
        if self._embedder is None:
            logger.info("Loading embedding model: %s", RAG_EMBEDDING_MODEL)
            self._embedder = SentenceTransformer(RAG_EMBEDDING_MODEL)
        return self._embedder

    @property
    def client(self) -> chromadb.ClientAPI:
        if self._client is None:
            os.makedirs(RAG_CHROMA_PERSIST_DIR, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=RAG_CHROMA_PERSIST_DIR,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
        return self._client

    @property
    def collection(self):
        if self._collection is None:
            self._collection = self.client.get_or_create_collection(
                name=RAG_COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    # -- indexing -----------------------------------------------------------

    def _load_documents(self) -> List[Dict[str, Any]]:
        """Load all .md / .txt files from the knowledge base directory."""
        docs: List[Dict[str, Any]] = []
        kb_dir = Path(RAG_KNOWLEDGE_BASE_DIR)
        if not kb_dir.exists():
            logger.warning("Knowledge base directory not found: %s", kb_dir)
            return docs

        for fpath in sorted(kb_dir.glob("**/*")):
            if fpath.suffix.lower() not in (".md", ".txt"):
                continue
            text = fpath.read_text(encoding="utf-8", errors="ignore")
            docs.append({
                "path": str(fpath),
                "filename": fpath.name,
                "content": text,
                "hash": _file_hash(str(fpath)),
            })
        return docs

    def build_index(self, force: bool = False) -> Dict[str, Any]:
        """
        Build (or rebuild) the vector index from knowledge-base documents.
        Returns stats about the indexing run.
        """
        documents = self._load_documents()
        if not documents:
            return {"status": "no_documents", "chunks": 0, "files": 0}

        # Check if rebuild is needed
        if not force and self.collection.count() > 0:
            existing_meta = self.collection.get(include=["metadatas"])
            existing_hashes = set()
            if existing_meta and existing_meta.get("metadatas"):
                for m in existing_meta["metadatas"]:
                    if m and m.get("file_hash"):
                        existing_hashes.add(m["file_hash"])
            current_hashes = {d["hash"] for d in documents}
            if current_hashes == existing_hashes:
                self._ready = True
                return {
                    "status": "up_to_date",
                    "chunks": self.collection.count(),
                    "files": len(documents),
                }

        # Clear existing collection and rebuild
        try:
            self.client.delete_collection(RAG_COLLECTION_NAME)
        except Exception:
            pass
        self._collection = None  # reset cached reference

        all_chunks: List[str] = []
        all_ids: List[str] = []
        all_metas: List[Dict] = []

        for doc in documents:
            chunks = _chunk_text(doc["content"])
            for i, chunk in enumerate(chunks):
                chunk_id = hashlib.md5(
                    f"{doc['filename']}::{i}::{chunk[:64]}".encode()
                ).hexdigest()
                all_chunks.append(chunk)
                all_ids.append(chunk_id)
                all_metas.append({
                    "source": doc["filename"],
                    "file_hash": doc["hash"],
                    "chunk_index": i,
                })

        if not all_chunks:
            return {"status": "no_chunks", "chunks": 0, "files": len(documents)}

        # Embed all chunks
        logger.info("Embedding %d chunks …", len(all_chunks))
        embeddings = self.embedder.encode(
            all_chunks, show_progress_bar=False, batch_size=32
        ).tolist()

        # Upsert into ChromaDB (in batches of 500)
        batch_size = 500
        for start in range(0, len(all_chunks), batch_size):
            end = start + batch_size
            self.collection.add(
                ids=all_ids[start:end],
                embeddings=embeddings[start:end],
                documents=all_chunks[start:end],
                metadatas=all_metas[start:end],
            )

        self._ready = True
        return {
            "status": "rebuilt",
            "chunks": len(all_chunks),
            "files": len(documents),
        }

    # -- retrieval ----------------------------------------------------------

    def retrieve(self, query: str, top_k: int = None,
                 filter_source: str = None) -> List[Dict[str, Any]]:
        """
        Retrieve the most relevant knowledge-base chunks for a query.

        Returns list of dicts: { text, source, score, chunk_index }
        """
        if not RAG_ENABLED:
            return []

        k = top_k or RAG_TOP_K

        # Ensure index exists
        if not self._ready:
            self.build_index()

        if self.collection.count() == 0:
            return []

        query_embedding = self.embedder.encode([query]).tolist()

        where_filter = {"source": filter_source} if filter_source else None

        results = self.collection.query(
            query_embeddings=query_embedding,
            n_results=min(k, self.collection.count()),
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        retrieved: List[Dict[str, Any]] = []
        if results and results.get("documents"):
            for doc, meta, dist in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            ):
                retrieved.append({
                    "text": doc,
                    "source": meta.get("source", "unknown"),
                    "chunk_index": meta.get("chunk_index", -1),
                    "score": round(1 - dist, 4),  # cosine similarity
                })

        return retrieved

    def retrieve_for_case(self, customer: dict, transactions: list,
                          analysis: dict, alert: dict,
                          top_k: int = None) -> str:
        """
        Build a case-specific query and retrieve relevant regulatory context.
        Returns a formatted string ready to inject into the LLM prompt.
        """
        if not RAG_ENABLED:
            return ""

        # Build a rich query from the case data
        patterns = [p["pattern"] for p in analysis.get("patterns_detected", [])]
        typologies = [t["typology"] for t in analysis.get("typology_matches", [])]

        query_parts = [
            f"SAR narrative for {alert.get('alert_type', 'suspicious activity')}",
            f"Risk level: {analysis.get('overall_risk', 'unknown')}",
        ]
        if patterns:
            query_parts.append(f"Detected patterns: {', '.join(patterns)}")
        if typologies:
            query_parts.append(f"Typologies: {', '.join(typologies)}")
        if any(t.get("is_international") for t in transactions):
            countries = list(set(
                t.get("counterparty_country", "")
                for t in transactions if t.get("is_international")
            ))
            query_parts.append(f"International transfers to: {', '.join(c for c in countries if c)}")
        if customer.get("pep_status"):
            query_parts.append("Subject is a Politically Exposed Person (PEP)")

        query = ". ".join(query_parts)

        # Retrieve from multiple angles for better coverage
        chunks = self.retrieve(query, top_k=top_k)

        # Also do a second targeted retrieval for each detected pattern
        seen_texts = {c["text"] for c in chunks}
        for pattern in patterns[:3]:  # limit to avoid too many queries
            extra = self.retrieve(
                f"AML typology red flags indicators for {pattern}",
                top_k=3,
            )
            for c in extra:
                if c["text"] not in seen_texts:
                    chunks.append(c)
                    seen_texts.add(c["text"])

        if not chunks:
            return ""

        # Sort by relevance score and deduplicate
        chunks.sort(key=lambda c: c["score"], reverse=True)

        # Format for injection into the prompt
        context_parts = [
            "REGULATORY AND TYPOLOGY REFERENCE CONTEXT (from knowledge base):",
            "=" * 60,
        ]
        for i, chunk in enumerate(chunks[:12], 1):  # cap at 12 chunks
            context_parts.append(
                f"\n[Reference {i}] (Source: {chunk['source']}, "
                f"Relevance: {chunk['score']:.2f})\n{chunk['text']}"
            )
        context_parts.append("\n" + "=" * 60)

        return "\n".join(context_parts)

    # -- status / info ------------------------------------------------------

    def get_status(self) -> Dict[str, Any]:
        """Return current RAG pipeline status."""
        try:
            count = self.collection.count() if RAG_ENABLED else 0
        except Exception:
            count = 0

        kb_dir = Path(RAG_KNOWLEDGE_BASE_DIR)
        files = list(kb_dir.glob("**/*.md")) + list(kb_dir.glob("**/*.txt")) \
            if kb_dir.exists() else []

        return {
            "enabled": RAG_ENABLED,
            "embedding_model": RAG_EMBEDDING_MODEL,
            "chunks_indexed": count,
            "knowledge_base_files": len(files),
            "knowledge_base_dir": str(kb_dir),
            "chroma_persist_dir": RAG_CHROMA_PERSIST_DIR,
            "collection_name": RAG_COLLECTION_NAME,
            "chunk_size": RAG_CHUNK_SIZE,
            "chunk_overlap": RAG_CHUNK_OVERLAP,
            "top_k": RAG_TOP_K,
            "ready": self._ready or count > 0,
        }


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_rag_instance: Optional[RAGPipeline] = None


def get_rag_pipeline() -> Optional["RAGPipeline"]:
    """Get or create the singleton RAG pipeline instance."""
    global _rag_instance
    if not RAG_DEPENDENCIES_AVAILABLE:
        logger.warning("RAG dependencies not installed – pipeline unavailable.")
        return None
    if _rag_instance is None:
        _rag_instance = RAGPipeline()
    return _rag_instance
