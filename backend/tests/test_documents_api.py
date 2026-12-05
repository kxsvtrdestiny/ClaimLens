from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.documents import Document, DocumentVersion, Evidence
from app.main import create_app

DOCUMENTS = "/api/v1/documents"


def upload(client, name, data):
    return client.post(DOCUMENTS + "/upload", files={"file": (name, data)})


@pytest.mark.parametrize("kind", ["pdf", "docx", "csv", "txt"])
def test_import_and_query(client, samples, tmp_path, kind):
    data = samples[kind]
    response = upload(client, f"../sample.{kind.upper()}", data)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["duplicate"] is False
    document = body["document"]
    assert document["filename"] == f"sample.{kind.upper()}"
    assert document["file_type"] == kind
    assert document["content_hash"] == sha256(data).hexdigest()
    assert document["current_version"] == 1
    url = f"{DOCUMENTS}/{document['id']}"
    assert client.get(DOCUMENTS).json() == [document]
    assert client.get(url).json() == document
    evidence = client.get(url + "/evidence").json()
    assert evidence
    assert len({item["evidence_id"] for item in evidence}) == len(evidence)
    for item in evidence:
        assert item["document_id"] == document["id"]
        assert item["document_version"] == 1
        assert item["locator"]
        assert item["content_hash"] == sha256(item["content"].encode()).hexdigest()
    with Session(client.app.state.engine) as session:
        version = session.scalar(select(DocumentVersion))
        assert version.document_id == document["id"]
        assert (tmp_path / version.storage_path).read_bytes() == data


def test_duplicate_and_changed_content(client, tmp_path):
    first = upload(client, "sample.txt", b"same").json()["document"]
    duplicate = upload(client, "renamed.txt", b"same")
    assert duplicate.status_code == 200
    assert duplicate.json() == {"document": first, "duplicate": True}
    changed = upload(client, "sample.txt", b"changed")
    assert changed.status_code == 201
    assert changed.json()["document"]["id"] != first["id"]
    assert len(list((tmp_path / "originals").iterdir())) == 2


def test_concurrent_duplicate_uploads(client, tmp_path):
    with ThreadPoolExecutor(max_workers=4) as executor:
        responses = list(executor.map(lambda _: upload(client, "a.txt", b"sample"), range(4)))
    assert sorted(response.status_code for response in responses) == [200, 200, 200, 201]
    assert len({response.json()["document"]["id"] for response in responses}) == 1
    assert len(list((tmp_path / "originals").iterdir())) == 1


@pytest.mark.parametrize(
    ("filename", "data", "status"),
    [
        ("sample.exe", b"data", 415),
        ("sample.txt", b"x" * 100_001, 413),
        ("sample.txt", b"", 422),
        ("sample.pdf", b"wrong", 422),
        ("sample.docx", b"wrong", 422),
        ("sample.csv", b"f1,f2\n1,2\n3", 422),
    ],
)
def test_rejected_import_has_no_side_effects(client, tmp_path, filename, data, status):
    response = upload(client, filename, data)
    assert response.status_code == status
    assert response.json()["detail"]
    with Session(client.app.state.engine) as session:
        for model in (Document, DocumentVersion, Evidence):
            assert session.scalar(select(func.count()).select_from(model)) == 0
    assert not list((tmp_path / "originals").iterdir())


def test_queries_after_restart(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        document = upload(client, "sample.txt", b"persisted").json()["document"]
    with TestClient(create_app(tmp_path)) as client:
        assert client.get(f"{DOCUMENTS}/{document['id']}/evidence").json()[0]["content"] == (
            "persisted"
        )
        assert client.get(DOCUMENTS + "/unknown").status_code == 404
        assert client.get(DOCUMENTS + "/unknown/evidence").status_code == 404


def test_streaming_multipart_limit(client, tmp_path):
    def chunks():
        yield (
            b'--upload\r\nContent-Disposition: form-data; name="file"; filename="large.txt"\r\n\r\n'
        )
        for _ in range(4):
            yield b"x" * 50_000
        yield b"\r\n--upload--\r\n"

    response = client.post(
        DOCUMENTS + "/upload",
        content=chunks(),
        headers={"Content-Type": "multipart/form-data; boundary=upload"},
    )
    assert response.status_code == 413, response.text
    assert client.get(DOCUMENTS).json() == []
    assert not list((tmp_path / "originals").iterdir())
