"""Owner-scoped document organization and duplicate detection."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.document import Document, DocumentChunk


def _document_path(document: Document) -> Path:
    extension = Path(document.filename).suffix.lower()
    return get_settings().upload_dir / f"{document.id}{extension}"


def _hash_document(document: Document) -> str | None:
    path = _document_path(document)
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def infer_document_tags(document: Document, chunks: Iterable[str]) -> list[str]:
    text = " ".join([document.filename, *chunks]).lower()
    tags: list[str] = []
    extension = Path(document.filename).suffix.lower()
    type_tags = {
        ".pdf": "pdf", ".docx": "word", ".xlsx": "spreadsheet",
        ".xls": "spreadsheet", ".pptx": "presentation", ".csv": "data",
        ".txt": "text", ".md": "text", ".json": "data",
    }
    if extension in type_tags:
        tags.append(type_tags[extension])
    category_patterns = {
        "invoice": r"\b(invoice|billing|payment due|amount due)\b",
        "contract": r"\b(contract|agreement|terms and conditions)\b",
        "report": r"\b(report|summary|findings|analysis)\b",
        "resume": r"\b(resume|cv|curriculum vitae|experience|skills)\b",
        "lease": r"\b(lease|tenant|landlord|rent)\b",
        "identity": r"\b(passport|national id|identity card|identification)\b",
    }
    for tag, pattern in category_patterns.items():
        if re.search(pattern, text, re.I):
            tags.append(tag)
    return list(dict.fromkeys(tags))


def organize_documents(db: Session, user_id: str) -> dict:
    documents = list(db.scalars(
        select(Document)
        .where(Document.user_id == user_id)
        .order_by(Document.created_at.desc())
    ))
    groups: dict[str, list[dict]] = {}
    duplicates: list[dict] = []
    hashes: dict[str, Document] = {}
    for document in documents:
        chunk_text = [
            row.text for row in db.scalars(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == document.id)
                .order_by(DocumentChunk.idx)
                .limit(20)
            )
        ]
        metadata = dict(document.metadata_json or {})
        tags = infer_document_tags(document, chunk_text)
        user_tags = [
            str(tag).strip().lower()
            for tag in metadata.get("tags", [])
            if isinstance(tag, str) and str(tag).strip()
        ]
        tags = list(dict.fromkeys([*tags, *user_tags]))
        content_hash = _hash_document(document)
        metadata.update({
            "tags": tags,
            "content_hash": content_hash,
        })
        document.metadata_json = metadata
        date_group = document.created_at.strftime("%Y-%m")
        type_group = tags[0] if tags else "other"
        key = f"{date_group}/{type_group}"
        groups.setdefault(key, []).append({
            "id": document.id,
            "filename": document.filename,
            "tags": tags,
            "size_bytes": document.size_bytes,
            "created_at": document.created_at.isoformat() if document.created_at else None,
        })
        if content_hash:
            if content_hash in hashes:
                duplicates.append({
                    "document_id": document.id,
                    "filename": document.filename,
                    "duplicate_of": hashes[content_hash].id,
                    "duplicate_of_filename": hashes[content_hash].filename,
                })
            else:
                hashes[content_hash] = document
    db.commit()
    return {
        "document_count": len(documents),
        "groups": groups,
        "duplicates": duplicates,
    }


def tag_document(db: Session, user_id: str, document_id: str, tags: list[str]) -> dict:
    document = db.get(Document, document_id)
    if document is None or document.user_id != user_id:
        return {"found": False}
    normalized = list(dict.fromkeys(
        str(tag).strip().lower()
        for tag in tags
        if isinstance(tag, str) and str(tag).strip()
    ))
    metadata = dict(document.metadata_json or {})
    metadata["tags"] = normalized
    document.metadata_json = metadata
    db.commit()
    return {
        "found": True,
        "document_id": document.id,
        "filename": document.filename,
        "tags": normalized,
    }


def find_documents(db: Session, user_id: str, query: str) -> list[dict]:
    needle = (query or "").strip().lower()
    documents = list(db.scalars(
        select(Document)
        .where(Document.user_id == user_id)
        .order_by(Document.created_at.desc())
    ))
    matches: list[dict] = []
    for document in documents:
        metadata = dict(document.metadata_json or {})
        tags = [str(tag).lower() for tag in metadata.get("tags", [])]
        chunk_text = " ".join(
            row.text for row in db.scalars(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == document.id)
                .order_by(DocumentChunk.idx)
            )
        ).lower()
        searchable = f"{document.filename} {' '.join(tags)} {chunk_text}".lower()
        if needle and needle not in searchable:
            continue
        matches.append({
            "id": document.id,
            "filename": document.filename,
            "status": document.status,
            "tags": tags,
            "size_bytes": document.size_bytes,
        })
    return matches


def merge_documents(db: Session, user_id: str, document_ids: list[str]) -> dict:
    unique_ids = list(dict.fromkeys(document_ids))
    documents = [
        db.get(Document, document_id)
        for document_id in unique_ids
    ]
    if not documents or any(document is None or document.user_id != user_id for document in documents):
        return {"found": False}
    sections: list[str] = []
    for document in documents:
        chunks = list(db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document.id)
            .order_by(DocumentChunk.idx)
        ))
        text = "\n".join(chunk.text for chunk in chunks).strip()
        sections.append(
            f"# {document.filename}\n\n{text or '[No extracted text available]'}"
        )
    merged = "\n\n---\n\n".join(sections)
    output_dir = get_settings().outputs_dir / user_id
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y%m%d%H%M%S")
    output = output_dir / f"merged_documents_{stamp}.txt"
    output.write_text(merged, encoding="utf-8")
    return {
        "found": True,
        "filename": output.name,
        "url": f"/api/files/{user_id}/{output.name}",
        "document_count": len(documents),
        "source_document_ids": unique_ids,
    }
