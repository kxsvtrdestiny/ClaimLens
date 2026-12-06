import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_claims_api import TEXT, TestProvider, import_txt

from app.db.models.claims import Claim, ClaimExtraction, Relation
from app.db.models.documents import Document, DocumentVersion, Evidence
from app.db.models.reports import AuditRun, Generation
from app.main import create_app
from app.schemas.reports import GeneratedText


class ReportProvider(TestProvider):
    def generate_structured(self, prompt, payload, schema):
        if schema is GeneratedText:
            self.calls.append(json.loads(payload))
            return GeneratedText(text=TEXT)
        return super().generate_structured(prompt, payload, schema)


def test_generation_records_input_evidence_and_reopens_pinned_report(tmp_path):
    provider = ReportProvider("compact_no_source")
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        doc = import_txt(client, "selected.txt", TEXT)
        other = import_txt(client, "private.txt", "Do not send this material")
        response = client.post(
            "/api/v1/generations",
            json={"instruction": "总结本月申请", "document_ids": [doc, doc]},
        )
        assert response.status_code == 201, response.text
        assert "generation;dur=" in response.headers["server-timing"]
        run = response.json()
        report = run["report"]
        assert report["kind"] == "generation"
        assert report["text"] == TEXT
        assert report["generation_prompt_version"] == "phase3-v1"
        (snapshot,) = report["material_versions"]
        assert (snapshot["document_id"], snapshot["document_version"]) == (doc, 1)
        (sent,) = report["generation_evidence"]
        assert (sent["document_id"], sent["excerpt"]) == (doc, TEXT)
        assert provider.calls[0]["evidence"] == [sent]
        assert other not in json.dumps(provider.calls)
        (claim,) = report["claims"]
        assert claim["source_type"] == "direct"
        assert claim["verification_status"] == "supported"
        (automatic,) = client.get(f"/api/v1/claims/{claim['id']}/verification").json()
        assert automatic["model"] is None
        assert automatic["citations"][0]["quote"] == TEXT
        assert automatic["citations"][0]["evidence"]["locator"]["line"] == 1
        (relation,) = claim["relations"]
        assert relation["evidence"]["evidence_id"] == sent["evidence_id"]
        assert relation["evidence"]["locator"]["line"] == 1

        # Simulate a new current version without changing the stored version or evidence.
        with Session(client.app.state.engine) as session, session.begin():
            original = session.get(DocumentVersion, snapshot["version_id"])
            session.add(
                DocumentVersion(
                    id="version2",
                    document_id=doc,
                    version_number=2,
                    storage_path=original.storage_path,
                    content_hash="changed",
                )
            )
            session.get(Document, doc).current_version = 2

    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        assert client.get(f"/api/v1/generations/{run['id']}").json() == run
        assert client.get(f"/api/v1/reports/{report['report_id']}").json() == report


def test_pasted_audit_with_no_materials_has_no_links(tmp_path):
    with TestClient(create_app(tmp_path, claim_provider=ReportProvider())) as client:
        import_txt(client, "unselected.txt", TEXT)
        response = client.post("/api/v1/audits", json={"text": TEXT})
        assert response.status_code == 201
        run = response.json()
        report = run["report"]
        assert report["kind"] == "audit"
        assert report["material_versions"] == []
        assert report["claims"][0]["relations"] == []
        assert report["claims"][0]["verification_status"] == "pending"
        assert client.get(f"/api/v1/audits/{run['id']}").json() == run


@pytest.mark.parametrize("kind", ["txt", "docx"])
def test_import_audit_uses_text_without_adding_material(tmp_path, kind):
    from io import BytesIO

    from docx import Document as WordDocument

    data = TEXT.encode("utf-8-sig")
    if kind == "docx":
        word = WordDocument()
        word.add_paragraph(TEXT)
        buffer = BytesIO()
        word.save(buffer)
        data = buffer.getvalue()
    with TestClient(create_app(tmp_path, claim_provider=ReportProvider())) as client:
        first = import_txt(client, "first.txt", TEXT)
        second = import_txt(client, "second.txt", "其他材料")
        response = client.post(
            "/api/v1/audits/import",
            data={"document_ids": [first, second]},
            files={"file": (f"input.{kind}", data)},
        )
        assert response.status_code == 201, response.text
        report = response.json()["report"]
        assert report["text"] == TEXT
        assert report["input_filename"] == f"input.{kind}"
        assert [item["document_id"] for item in report["material_versions"]] == [first, second]
        assert report["claims"][0]["relations"][0]["evidence"]["document_id"] == first
        assert len(client.get("/api/v1/documents").json()) == 2


@pytest.mark.parametrize(
    ("name", "data", "status"),
    [
        ("wrong.png", b"png", 415),
        ("broken.pdf", b"pdf", 422),
        ("broken.docx", b"bad", 422),
        ("empty.txt", b"", 422),
        ("large.txt", b"x" * (2 * 1024 * 1024 + 1), 413),
    ],
)
def test_rejected_audit_file_does_not_call_model(tmp_path, name, data, status):
    provider = ReportProvider()
    with TestClient(
        create_app(tmp_path, max_upload_bytes=2 * 1024 * 1024, claim_provider=provider)
    ) as client:
        response = client.post("/api/v1/audits/import", files={"file": (name, data)})
        assert response.status_code == status
        assert not provider.calls


def test_generation_failure_after_writing_leaves_no_partial_run(tmp_path):
    provider = ReportProvider("bad_quote")
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        doc = import_txt(client, "selected.txt", TEXT)
        response = client.post(
            "/api/v1/generations", json={"instruction": TEXT, "document_ids": [doc]}
        )
        assert response.status_code == 502
        assert len(provider.calls) == 2
        with Session(client.app.state.engine) as session:
            for model in (Generation, AuditRun, Claim, ClaimExtraction, Relation):
                assert session.scalar(select(func.count()).select_from(model)) == 0
            assert session.scalar(select(func.count()).select_from(Evidence)) == 1


def test_report_request_validation_and_missing_records(tmp_path):
    provider = ReportProvider()
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        assert (
            client.post(
                "/api/v1/generations", json={"instruction": TEXT, "document_ids": []}
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/audits", json={"text": TEXT, "document_ids": ["missing"]}
            ).status_code
            == 404
        )
        assert not provider.calls
        for url in ("generations", "audits", "reports"):
            assert client.get(f"/api/v1/{url}/missing").status_code == 404


def test_only_exactly_supported_claim_gets_an_automatic_record(tmp_path):
    from app.schemas.claims import DraftClaims

    class TwoClaimProvider(ReportProvider):
        def generate_structured(self, prompt, payload, schema):
            result = super().generate_structured(prompt, payload, schema)
            if schema is DraftClaims:
                result.claims.append(
                    result.claims[0].model_copy(
                        update={
                            "text": "12份申请需要补充材料。",
                            "source_quote": "其中 12 份需要补充材料。",
                        }
                    )
                )
            return result

    provider = TwoClaimProvider("compact_no_source")
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        doc = import_txt(client, "source.txt", TEXT)
        report = (
            client.post(
                "/api/v1/audits",
                json={
                    "text": TEXT + "其中 12 份需要补充材料。",
                    "document_ids": [doc],
                },
            )
            .raise_for_status()
            .json()["report"]
        )
        supported, pending = report["claims"]
        assert supported["verification_status"] == "supported"
        assert pending["verification_status"] == "pending"
        assert len(provider.calls) == 2
        assert client.get(f"/api/v1/claims/{pending['id']}/verification").json() == []
        (record,) = client.get(f"/api/v1/claims/{supported['id']}/verification").json()
        assert record["citations"][0]["quote"] == TEXT


def test_possible_conflict_leaves_an_exact_claim_pending(tmp_path):
    provider = ReportProvider("compact_no_source")
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        doc = import_txt(client, "source.txt", TEXT + "\n本月处理了 24 份申请。")
        report = (
            client.post(
                "/api/v1/audits",
                json={
                    "text": TEXT,
                    "document_ids": [doc],
                },
            )
            .raise_for_status()
            .json()["report"]
        )
        (claim,) = report["claims"]
        assert claim["source_type"] == "direct"
        assert claim["verification_status"] == "pending"
        assert client.get(f"/api/v1/claims/{claim['id']}/verification").json() == []
