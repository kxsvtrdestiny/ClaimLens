from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_claims_api import TEXT, TestProvider, import_txt
from test_verification import VerificationProvider

from app.db.models.documents import DocumentVersion
from app.main import create_app

BASE = "/api/v1"
OTHER = "另有一项独立记录。"
REPLACED = TEXT.replace("42", "24")


def audit(client, document_ids):
    result = client.post(BASE + "/audits", json={"text": TEXT, "document_ids": document_ids})
    return result.raise_for_status().json()["report"]["claims"][0]["id"]


def post_version(client, document_id, text, route="versions", filename="update.txt"):
    return client.post(
        f"{BASE}/documents/{document_id}/{route}", files={"file": (filename, text.encode())}
    )


def status(client, claim_id):
    return client.get(f"{BASE}/claims/{claim_id}").raise_for_status().json()["verification_status"]


def depends(client, child, parent):
    return client.post(
        f"{BASE}/claims/{child}/dependencies",
        json={
            "upstream_id": parent,
            "rationale": "该结论由前一条主张推导。",
        },
    )


def test_evidence_diff_indirect_impact_and_reaudit(tmp_path):
    provider = VerificationProvider()
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        source = import_txt(client, "source.txt", f"{TEXT}\n{OTHER}")
        unrelated = import_txt(client, "other.txt", TEXT)
        root = audit(client, [source])
        child = audit(client, [])
        leaf = audit(client, [])
        protected = audit(client, [unrelated])
        assert depends(client, child, root).status_code == 201
        assert depends(client, leaf, child).status_code == 201
        assert depends(client, root, leaf).status_code == 409
        verify_url = f"{BASE}/claims/{root}/verification"
        (initial,) = client.get(verify_url).raise_for_status().json()
        assert initial["verification_status"] == "supported"

        # Move unchanged evidence so the dependency refers to an earlier version.
        moved = post_version(client, source, f"新增行。\n{TEXT}\n{OTHER}").raise_for_status().json()
        assert [change["kind"] for change in moved["changes"]] == ["added"]
        assert moved["affected"] == []
        assert status(client, root) == "supported"

        replacement = f"新增行。\n{REPLACED}\n{OTHER}"
        preview = (
            post_version(client, source, replacement, route="check-changes")
            .raise_for_status()
            .json()
        )
        assert [change["kind"] for change in preview["changes"]] == ["modified"]
        assert {item["claim"]["id"] for item in preview["affected"]} == {root, child, leaf}
        assert status(client, root) == "supported"
        assert len(client.get(f"{BASE}/documents/{source}/versions").json()) == 2

        saved = post_version(client, source, replacement)
        assert saved.status_code == 201, saved.text
        result = saved.json()
        assert result["version"]["version_number"] == 3
        assert result["changes"][0]["before"]["content"] == TEXT
        assert result["changes"][0]["after"]["content"] == REPLACED
        assert all(status(client, id_) == "needs_reaudit" for id_ in (root, child, leaf))
        assert status(client, protected) == "supported"
        graph = client.get(f"{BASE}/claims/{leaf}/lineage").raise_for_status().json()
        pairs = {(edge["source"], edge["target"]) for edge in graph["edges"]}
        assert (f"claim:{root}", f"claim:{child}") in pairs
        assert (f"claim:{child}", f"claim:{leaf}") in pairs
        assert any(a.startswith("evidence:") and b == f"claim:{root}" for a, b in pairs)
        assert client.get(verify_url).json() == [initial]

        provider.status = "contradicted"
        recheck = client.post(verify_url).raise_for_status().json()
        assert recheck["verification_status"] == "contradicted"
        assert all(item["evidence"]["document_version"] == 3 for item in recheck["citations"])
        assert recheck["citations"][0]["evidence"]["content"] == REPLACED
        assert client.get(verify_url).json() == [recheck, initial]
        assert status(client, child) == "needs_reaudit"

    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        versions = client.get(f"{BASE}/documents/{source}/versions").json()
        assert [item["version_number"] for item in versions] == [3, 2, 1]
        affected = client.get(f"{BASE}/documents/{source}/affected-claims").json()
        assert {item["claim"]["id"] for item in affected} == {root, child, leaf}
        assert (
            client.get(f"{BASE}/documents/{source}/versions/3").json()["changes"]
            == result["changes"]
        )
        with Session(client.app.state.engine) as session:
            original = session.scalar(
                select(DocumentVersion).where(
                    DocumentVersion.document_id == source, DocumentVersion.version_number == 1
                )
            )
            assert (Path(tmp_path) / original.storage_path).read_text() == f"{TEXT}\n{OTHER}"


def test_unchanged_hash_and_parse_errors_do_not_create_versions(tmp_path):
    with TestClient(create_app(tmp_path, claim_provider=TestProvider())) as client:
        source = import_txt(client, "source.txt", TEXT)
        identical = post_version(client, source, TEXT)
        assert identical.status_code == 200
        assert identical.json()["identical"]
        assert post_version(client, source, "  ").status_code == 422
        assert post_version(client, source, "x", filename="wrong.csv").status_code == 409
        assert len(client.get(f"{BASE}/documents/{source}/versions").json()) == 1
        assert len(list((tmp_path / "originals").iterdir())) == 1


def test_deletion_and_metadata_only_change_with_unchanged_claim(tmp_path):
    with TestClient(create_app(tmp_path, claim_provider=TestProvider())) as client:
        source = import_txt(client, "source.txt", f"{TEXT}\n{OTHER}\n")
        claim = audit(client, [source])
        no_change = post_version(client, source, f"{TEXT}\r\n{OTHER}\r\n").raise_for_status().json()
        assert no_change["changes"] == []
        assert status(client, claim) == "supported"
        deleted = post_version(client, source, OTHER).raise_for_status().json()
        assert [item["kind"] for item in deleted["changes"]] == ["deleted"]
        assert {item["claim"]["id"] for item in deleted["affected"]} == {claim}
        assert status(client, claim) == "needs_reaudit"


def test_adding_dependency_after_update_propagates_unresolved_impacts(tmp_path):
    with TestClient(create_app(tmp_path, claim_provider=TestProvider())) as client:
        source = import_txt(client, "source.txt", TEXT)
        root = audit(client, [source])
        child = audit(client, [])
        post_version(client, source, REPLACED).raise_for_status()
        assert depends(client, child, root).status_code == 201
        assert status(client, child) == "needs_reaudit"
        records = client.get(f"{BASE}/documents/{source}/affected-claims").json()
        assert {item["claim"]["id"] for item in records} == {root, child}


def test_csv_header_rename_changes_cell_meaning_even_with_same_value(tmp_path):
    with TestClient(create_app(tmp_path, claim_provider=TestProvider())) as client:
        imported = (
            client.post(
                BASE + "/documents/upload", files={"file": ("source.csv", b"accepted\n42\n")}
            )
            .raise_for_status()
            .json()["document"]["id"]
        )
        result = post_version(client, imported, "rejected\n42\n", filename="source.csv")
        (change,) = result.raise_for_status().json()["changes"]
        assert change["kind"] == "modified"
        assert change["before"]["locator"]["column"] == "accepted"
        assert change["after"]["locator"]["column"] == "rejected"


def test_verification_in_flight_cannot_clear_new_invalidation(tmp_path):
    from app.schemas.verification import SemanticCheck

    class UpdatingProvider(VerificationProvider):
        def generate_structured(self, prompt, payload, schema):
            result = super().generate_structured(prompt, payload, schema)
            if schema is SemanticCheck:
                post_version(client, source, REPLACED).raise_for_status()
            return result

    with TestClient(create_app(tmp_path, claim_provider=UpdatingProvider())) as client:
        source = import_txt(client, "source.txt", TEXT)
        claim = audit(client, [source])
        url = f"{BASE}/claims/{claim}/verification"
        before = client.get(url).raise_for_status().json()
        assert client.post(url).status_code == 409
        assert status(client, claim) == "needs_reaudit"
        assert client.get(url).json() == before
