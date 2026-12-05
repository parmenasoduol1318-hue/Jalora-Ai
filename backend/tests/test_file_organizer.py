from app.config import get_settings
from app.database.session import SessionLocal
from app.models.document import Document
from app.models.user import User, new_id
from app.services.file_organizer import (
    find_documents,
    merge_documents,
    organize_documents,
    tag_document,
)


def _create_document(db, user_id: str, filename: str, content: bytes) -> Document:
    document = Document(
        user_id=user_id,
        filename=filename,
        mime_type="text/plain",
        size_bytes=len(content),
        status="ready",
        progress=100,
    )
    db.add(document)
    db.flush()
    get_settings().upload_dir.mkdir(parents=True, exist_ok=True)
    path = get_settings().upload_dir / f"{document.id}.txt"
    path.write_bytes(content)
    return document


def test_file_organization_tags_search_duplicates_and_merge():
    with SessionLocal() as db:
        user = User(
            id=new_id(),
            email="file-organizer@test.com",
            name="File Organizer",
            password_hash="test",
        )
        db.add(user)
        db.flush()
        first = _create_document(db, user.id, "lease-agreement.txt", b"Lease agreement tenant landlord rent")
        duplicate = _create_document(db, user.id, "lease-copy.txt", b"Lease agreement tenant landlord rent")
        second = _create_document(db, user.id, "invoice.txt", b"Invoice amount due payment")
        db.commit()

        organized = organize_documents(db, user.id)
        assert organized["document_count"] == 3
        assert organized["duplicates"]
        assert organized["duplicates"][0]["duplicate_of"] in {first.id, duplicate.id}

        tagged = tag_document(db, user.id, first.id, ["contracts", "kenya"])
        assert tagged["found"] is True
        assert tagged["tags"] == ["contracts", "kenya"]

        matches = find_documents(db, user.id, "lease")
        assert {row["id"] for row in matches} >= {first.id, duplicate.id}

        merged = merge_documents(db, user.id, [first.id, second.id])
        assert merged["found"] is True
        assert merged["document_count"] == 2
        output = get_settings().outputs_dir / user.id / merged["filename"]
        assert output.is_file()
