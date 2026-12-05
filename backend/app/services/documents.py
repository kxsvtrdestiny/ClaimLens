from hashlib import sha256
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models.documents import Document, DocumentVersion, Evidence
from app.parsers import parse_file
from app.schemas.documents import EvidenceResponse


class MaterialRevisionConflict(ValueError):
    pass


def current_revisions(session, document_ids):
    return dict(
        session.execute(
            select(Document.id, Document.current_version).where(Document.id.in_(document_ids))
        ).all()
    )


def lock_material_versions(session, expected):
    session.execute(text("BEGIN IMMEDIATE"))
    if current_revisions(session, list(expected)) != expected:
        raise MaterialRevisionConflict(
            "Selected materials changed during processing. Run it again."
        )


def import_document(engine, directory, filename, file_type, data):
    digest = sha256(data).hexdigest()
    query = select(Document).where(Document.file_type == file_type, Document.content_hash == digest)
    with Session(engine, expire_on_commit=False) as session:
        existing = session.scalar(query)
        if existing:
            return existing, True
        session.rollback()
        fragments = parse_file(file_type, data)
        # Serialize the final duplicate check and insert across concurrent uploads.
        session.execute(text("BEGIN IMMEDIATE"))
        existing = session.scalar(query)
        if existing:
            return existing, True

        document_id, version_id = uuid4().hex, uuid4().hex
        relative_path = f"originals/{version_id}.{file_type}"
        original = directory / relative_path
        document = Document(
            id=document_id,
            filename=filename,
            file_type=file_type,
            storage_path=relative_path,
            content_hash=digest,
            current_version=1,
        )
        created = False
        try:
            with original.open("xb") as stream:
                created = True
                stream.write(data)
            session.add(document)
            session.flush()
            session.add(
                DocumentVersion(
                    id=version_id,
                    document_id=document_id,
                    version_number=1,
                    content_hash=digest,
                    storage_path=relative_path,
                )
            )
            session.flush()
            session.add_all(build_evidence(document_id, version_id, fragments))
            session.commit()
        except Exception:
            session.rollback()
            if created:
                original.unlink(missing_ok=True)
            raise
        return document, False


def build_evidence(document_id, version_id, fragments):
    return [
        Evidence(
            id=uuid4().hex,
            document_id=document_id,
            version_id=version_id,
            evidence_type=fragment.evidence_type,
            content=fragment.content,
            locator_json=fragment.locator,
            position=position,
            content_hash=sha256(fragment.content.encode("utf-8")).hexdigest(),
        )
        for position, fragment in enumerate(fragments)
    ]


def get_evidence(session, document_id):
    rows = session.execute(
        select(Evidence, DocumentVersion.version_number)
        .join(DocumentVersion, Evidence.version_id == DocumentVersion.id)
        .where(Evidence.document_id == document_id)
        .order_by(DocumentVersion.version_number, Evidence.position)
    )
    return [evidence_response(evidence, version) for evidence, version in rows]


def evidence_response(evidence, version):
    return EvidenceResponse(
        evidence_id=evidence.id,
        document_id=evidence.document_id,
        document_version=version,
        evidence_type=evidence.evidence_type,
        content=evidence.content,
        locator=evidence.locator_json,
        content_hash=evidence.content_hash,
    )
