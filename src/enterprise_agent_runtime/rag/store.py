"""Load and chunk the sample enterprise knowledge base."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class DocumentChunk:
    doc_id: str
    chunk_id: str
    title: str
    text: str
    source: str
    metadata: dict[str, str]


def chunk_markdown(text: str, *, max_chars: int = 700) -> list[str]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 2 <= max_chars:
            buf = f"{buf}\n\n{para}".strip()
        else:
            if buf:
                chunks.append(buf)
            if len(para) <= max_chars:
                buf = para
            else:
                for i in range(0, len(para), max_chars):
                    chunks.append(para[i : i + max_chars])
                buf = ""
    if buf:
        chunks.append(buf)
    return chunks or [text.strip()]


def load_knowledge_dir(path: Path) -> list[DocumentChunk]:
    chunks: list[DocumentChunk] = []
    if not path.exists():
        return chunks
    for file in sorted(path.glob("*.md")):
        body = file.read_text(encoding="utf-8")
        title = next((ln[2:].strip() for ln in body.splitlines() if ln.startswith("# ")), file.stem)
        doc_id = file.stem
        for idx, piece in enumerate(chunk_markdown(body)):
            chunks.append(
                DocumentChunk(
                    doc_id=doc_id,
                    chunk_id=f"{doc_id}::c{idx}",
                    title=title,
                    text=piece,
                    source=str(file.name),
                    metadata={"path": str(file)},
                )
            )
    return chunks
