import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.claims import Claim, ClaimExtraction, Relation
from app.main import create_app
from app.providers.deepseek import DeepSeekProvider, ProviderTimeout
from app.schemas.claims import DraftClaims

CLAIMS = "/api/v1/claims"
TEXT = "本月处理了 42 份申请。"
DRAFT = {
    "text": TEXT,
    "source_quote": TEXT,
    "claim_type": "number",
    "entities": ["申请"],
    "quantities": [{"value": "42", "unit": "份"}],
    "conditions": ["本月"],
}


class TestProvider:
    __test__ = False
    model = "test-double"

    def __init__(self, mode="normal"):
        self.mode = mode
        self.calls = []

    def generate_structured(self, prompt, payload, schema):
        content = json.loads(payload)
        self.calls.append(content)
        if self.mode == "timeout":
            raise ProviderTimeout("DeepSeek request timed out")
        if schema is DraftClaims:
            draft = {**DRAFT}
            if self.mode in {"compact", "compact_no_source"}:
                draft["text"] = "本月处理了42份申请。"
            if self.mode == "bad_quote":
                draft["source_quote"] = "不存在的原文"
            return schema.model_validate({"claims": [draft]})
        assessments = []
        for item in content:
            candidates = item["candidates"]
            ids = [candidate["id"] for candidate in candidates[:1]]
            if self.mode == "compact_no_source":
                ids = []
            if self.mode == "foreign_id":
                ids = ["hallucinated"]
            assessments.append(
                {
                    "source_type": "direct" if ids else "model_generated",
                    "rationale": "原文一致" if ids else "未建立来源",
                    "evidence_ids": ids,
                    "needs_human_review": not ids,
                }
            )
        return schema.model_validate({"assessments": assessments})


def import_txt(client, filename, content):
    response = client.post("/api/v1/documents/upload", files={"file": (filename, content.encode())})
    return response.raise_for_status().json()["document"]["id"]


def extract(client, *document_ids):
    return client.post(CLAIMS + "/extract", json={"text": TEXT, "document_ids": document_ids})


def test_extraction_scopes_candidates_and_persists_relations(tmp_path):
    provider = TestProvider()
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        selected = import_txt(client, "selected.txt", f"{TEXT}\n无关的一行\n")
        other = import_txt(client, "unselected.txt", TEXT)
        response = extract(client, selected, selected)
        assert response.status_code == 201, response.text
        result = response.json()
        (claim,) = result["claims"]
        assert claim["verification_status"] == "pending"
        assert claim["source_type"] == "direct"
        assert claim["source_rationale"] == "原文一致"
        assert claim["quantities"] == [{"value": "42", "unit": "份"}]
        assert claim["source_quote"] == TEXT
        candidate = claim["candidates"][0]
        assert candidate["document_id"] == selected
        assert candidate["locator"]["line"] == 1
        assert {item["document_id"] for item in provider.calls[1][0]["candidates"]} == {selected}
        assert other not in json.dumps(provider.calls)
        with Session(client.app.state.engine) as session:
            extraction = session.get(ClaimExtraction, result["report_id"])
            assert extraction.document_ids == [selected]
            assert extraction.model == provider.model
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        path = f"{CLAIMS}/{claim['id']}"
        claim.pop("candidates")
        assert client.get(path).json() == claim
        (relation,) = client.get(path + "/relations").json()
        assert relation["source_node_id"] == claim["id"]
        assert relation["target_node_id"] == candidate["evidence_id"]
        assert relation["relation_type"] == "DERIVED_FROM"
        assert relation["evidence"] == candidate


def test_no_documents_does_not_search_the_material_library(tmp_path):
    provider = TestProvider()
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        import_txt(client, "hidden.txt", TEXT)
        (claim,) = extract(client).raise_for_status().json()["claims"]
        assert claim["candidates"] == []
        assert claim["needs_human_review"]
        assert claim["source_type"] == "model_generated"
        assert client.get(f"{CLAIMS}/{claim['id']}/relations").json() == []
        assert client.get(f"{CLAIMS}/unknown").status_code == 404
        assert client.get(f"{CLAIMS}/unknown/relations").status_code == 404


@pytest.mark.parametrize(
    ("mode", "status"), [("bad_quote", 502), ("foreign_id", 502), ("timeout", 504)]
)
def test_provider_failures_write_no_claim_data(tmp_path, mode, status):
    with TestClient(create_app(tmp_path, claim_provider=TestProvider(mode))) as client:
        document_id = import_txt(client, "selected.txt", TEXT)
        assert extract(client, document_id).status_code == status
        with Session(client.app.state.engine) as session:
            for model in (ClaimExtraction, Claim, Relation):
                assert session.scalar(select(func.count()).select_from(model)) == 0


def test_unknown_document_is_rejected_before_model_call(tmp_path):
    provider = TestProvider()
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        assert extract(client, "unknown").status_code == 404
        assert not provider.calls


def test_missing_key_returns_503(tmp_path):
    provider = DeepSeekProvider("", "https://api.deepseek.com", "deepseek-chat")
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        assert extract(client).status_code == 503


@pytest.mark.parametrize("mode", ["compact", "compact_no_source"])
def test_chinese_layout_spacing_preserves_direct_source(tmp_path, mode):
    with TestClient(create_app(tmp_path, claim_provider=TestProvider(mode))) as client:
        selected = import_txt(client, "source.txt", TEXT)
        (claim,) = extract(client, selected).raise_for_status().json()["claims"]
        assert claim["source_type"] == "direct"
        assert claim["verification_status"] == "pending"
        (relation,) = client.get(f"{CLAIMS}/{claim['id']}/relations").raise_for_status().json()
        assert relation["evidence"]["content"] == TEXT


def test_literal_fallback_does_not_join_separate_digits(tmp_path):
    provider = TestProvider("compact_no_source")
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        document_id = import_txt(client, "source.txt", "本月处理了 4 2 份申请。")
        (claim,) = extract(client, document_id).raise_for_status().json()["claims"]
        assert claim["candidates"]
        assert claim["source_type"] == "model_generated"
