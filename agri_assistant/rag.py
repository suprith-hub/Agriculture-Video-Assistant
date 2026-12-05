"""PDF-grounded retrieval: pick the reference PDFs that match the diagnosed
class, embed them into a persistent Chroma store and retrieve relevant chunks."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Dict, List

from .config import Settings

_STOP = {"the", "a", "of", "and", "in", "on", "for", "to", "plant", "leaf", "leaves", "pdf", "deficiency", "disease", "healthy"}


def tokens(text: str) -> set:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP and len(t) > 1}


def find_documents(label: str, knowledge_dir: Path) -> List[Path]:
    """PDFs in `knowledge_dir` whose filename best overlaps the class label.

    e.g. label "rice_plant_lacks_nutrients/Nitrogen(N)" matches `Rice.pdf`;
    label "Apple___Black_rot" matches `Apple_Black_rot.pdf` over `Apple_scab.pdf`.
    Returns [] when nothing overlaps."""
    knowledge_dir = Path(knowledge_dir)
    if not knowledge_dir.is_dir():
        return []
    want = tokens(label)
    scored = [(len(want & tokens(p.stem)), p) for p in sorted(knowledge_dir.glob("*.pdf"))]
    best = max((s for s, _ in scored), default=0)
    return [p for s, p in scored if s == best] if best > 0 else []


class KnowledgeBase:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._stores: Dict[str, object] = {}

    def _key(self, docs: List[Path]) -> str:
        h = hashlib.sha1()
        for p in docs:
            st = p.stat()
            h.update(f"{p.name}:{st.st_size}:{int(st.st_mtime)}".encode())
        h.update(f"{self.settings.embedding_model}:{self.settings.chunk_size}:{self.settings.chunk_overlap}".encode())
        return h.hexdigest()[:16]

    def _store_for(self, docs: List[Path]):
        key = self._key(docs)
        if key in self._stores:
            return self._stores[key]
        from langchain_chroma import Chroma
        from langchain_community.document_loaders import PyPDFLoader
        from langchain_openai import OpenAIEmbeddings
        from langchain_text_splitters import RecursiveCharacterTextSplitter

        store = Chroma(
            collection_name=f"kb_{key}",
            embedding_function=OpenAIEmbeddings(model=self.settings.embedding_model),
            persist_directory=str(self.settings.vector_dir / key),
        )
        if not store.get(limit=1)["ids"]:  # embed only once per document set
            splitter = RecursiveCharacterTextSplitter(chunk_size=self.settings.chunk_size, chunk_overlap=self.settings.chunk_overlap)
            chunks = []
            for p in docs:
                chunks.extend(splitter.split_documents(PyPDFLoader(str(p)).load()))
            if chunks:
                store.add_documents(chunks)
        self._stores[key] = store
        return store

    def retrieve(self, label: str, question: str) -> List[str]:
        """Return text chunks (prefixed with their source) relevant to `question`."""
        docs = find_documents(label, self.settings.knowledge_dir)
        if not docs:
            return []
        store = self._store_for(docs)
        hits = store.similarity_search(question, k=self.settings.top_k)
        return [f"[{Path(h.metadata.get('source', '?')).name} p.{h.metadata.get('page', '?')}] {h.page_content}" for h in hits]
