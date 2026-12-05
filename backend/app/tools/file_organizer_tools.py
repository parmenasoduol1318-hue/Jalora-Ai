"""Owner-scoped advanced file organization tools."""
from __future__ import annotations

from app.context import get_tool_context
from app.database.session import SessionLocal
from app.errors import ToolResult
from app.services.file_organizer import (
    find_documents,
    merge_documents,
    organize_documents,
    tag_document,
)
from app.tools.base import PermissionLevel, registry


async def organize_files() -> ToolResult:
    """Organize the user's documents into date/type groups, infer tags and detect duplicate files."""
    user_id = get_tool_context().user_id
    with SessionLocal() as db:
        result = organize_documents(db, user_id)
    return ToolResult.ok(
        f"Organized {result['document_count']} documents.",
        result,
    )


async def tag_file(document_id: str, tags: list[str]) -> ToolResult:
    """Add persistent metadata tags to one of the user's uploaded documents."""
    user_id = get_tool_context().user_id
    with SessionLocal() as db:
        result = tag_document(db, user_id, document_id, tags)
    if not result["found"]:
        return ToolResult.fail(
            "DOCUMENT_NOT_FOUND",
            "Document not found.",
            message="The document is not available to this account.",
        )
    return ToolResult.ok(
        f"Tagged document '{result['filename']}'.",
        result,
    )


async def find_files(query: str = "") -> ToolResult:
    """Find the user's documents by filename, tags or extracted text."""
    user_id = get_tool_context().user_id
    with SessionLocal() as db:
        matches = find_documents(db, user_id, query)
    return ToolResult.ok(
        f"Found {len(matches)} matching documents.",
        {"query": query, "documents": matches},
    )


async def merge_documents_tool(document_ids: list[str]) -> ToolResult:
    """Merge two or more owned documents into a downloadable text report."""
    if len(document_ids) < 2:
        return ToolResult.fail(
            "INVALID_DOCUMENT_SELECTION",
            "Select at least two documents.",
            message="Select at least two documents to merge.",
        )
    user_id = get_tool_context().user_id
    with SessionLocal() as db:
        result = merge_documents(db, user_id, document_ids)
    if not result["found"]:
        return ToolResult.fail(
            "DOCUMENT_NOT_FOUND",
            "One or more documents are not available.",
            message="One or more selected documents are not available to this account.",
        )
    return ToolResult.ok(
        f"Merged {result['document_count']} documents.",
        result,
    )


registry.register(
    organize_files,
    permission=PermissionLevel.AUTO,
    category="documents",
    tags=["files", "organize", "documents"],
)
registry.register(
    tag_file,
    permission=PermissionLevel.AUTO,
    category="documents",
    tags=["files", "tag", "metadata"],
)
registry.register(
    find_files,
    permission=PermissionLevel.AUTO,
    category="documents",
    tags=["files", "search", "documents"],
)
registry.register(
    merge_documents_tool,
    permission=PermissionLevel.CONFIRM,
    category="documents",
    tags=["files", "merge", "output"],
)
