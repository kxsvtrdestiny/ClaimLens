import json

import pytest
from fastapi.testclient import TestClient
from test_claims_api import TestProvider, import_txt

from app.engines.verification import compare_quantities
from app.main import create_app
from app.schemas.verification import SemanticCheck
from app.services.verification import evaluate


class VerificationProvider(TestProvider):
    def __init__(self, status="supported", invalid_quote=False):
        super().__init__()
        self.status = status
        self.invalid_quote = invalid_quote

    def generate_structured(self, prompt, payload, schema):
        if schema is not SemanticCheck:
            return super().generate_structured(prompt, payload, schema)
        excerpts = json.loads(payload)["evidence"]
        self.calls.append(excerpts)
        evidence_id, quote = next(iter(excerpts.items()))
        return SemanticCheck(
            status=self.status,
            reason="Checked the nominated evidence.",
            citations=[
                {"evidence_id": evidence_id, "quote": "invented" if self.invalid_quote else quote}
            ],
        )


@pytest.mark.parametrize(
    ("claim", "evidence", "kind"),
    [
        ("本月处理了 42 份申请。", "本月处理了 24 份申请。", "number"),
        ("样品质量为 42 毫克。", "样品质量为 42 克。", "unit"),
        ("模型训练了 50 轮。", "模型训练了 40 轮。", "condition"),
    ],
)
def test_rules_detect_comparable_mismatches(claim, evidence, kind):
    assert any(
        rule.kind == kind and rule.result == "mismatch"
        for rule in compare_quantities(claim, "one", evidence)
    )


def test_rule_preserves_condition_context_and_equivalent_units():
    assert compare_quantities("模型 A 训练了 50 轮。", "one", "模型 B 训练了 40 轮。") == []
    assert compare_quantities("样品为 1 克。", "one", "实验耗时 4 秒。") == []
    equivalent = compare_quantities("样品为 1 克。", "one", "样品为 1000 毫克。")
    assert len(equivalent) == 2 and all(rule.result == "match" for rule in equivalent)


def create_external_claim(client, materials):
    response = client.post(
        "/api/v1/audits",
        json={
            "text": "本月处理了 42 份申请。",
            "document_ids": materials,
        },
    )
    return response.raise_for_status().json()["report"]["claims"][0]["id"]


def test_verification_history_survives_restart_and_updates_report(tmp_path):
    provider = VerificationProvider()
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        source = import_txt(client, "source.txt", "本月处理了 42 份申请。")
        import_txt(client, "unselected.txt", "本月处理了 88 份申请。")
        claim = create_external_claim(client, [source])
        url = f"/api/v1/claims/{claim}/verification"
        (automatic,) = client.get(url).raise_for_status().json()
        first = client.post(url).raise_for_status().json()
        assert first["verification_status"] == "supported"
        assert first["citations"][0]["evidence"]["document_id"] == source
        assert first["citations"][0]["evidence"]["locator"]["line"] == 1
        assert len(provider.calls[-1]) == 1
        second = client.post(url).raise_for_status().json()
        assert second["id"] != first["id"]
        claim_detail = client.get(f"/api/v1/claims/{claim}").json()
        assert claim_detail["verification_status"] == "supported"
        report = client.get(f"/api/v1/reports/{claim_detail['report_id']}").json()
        assert report["claims"][0]["verification_status"] == "supported"
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        assert client.get(url).json() == [second, first, automatic]


def test_missing_evidence_is_unsupported_without_a_model_call(tmp_path):
    provider = VerificationProvider()
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        claim = create_external_claim(client, [])
        call_count = len(provider.calls)
        result = client.post(f"/api/v1/claims/{claim}/verification").raise_for_status().json()
        assert result["verification_status"] == "unsupported"
        assert result["citations"] == []
        assert len(provider.calls) == call_count


def test_contradiction_and_invalid_citation_do_not_overwrite_history(tmp_path):
    provider = VerificationProvider("contradicted")
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        source = import_txt(client, "source.txt", "本月处理了 24 份申请。")
        claim = create_external_claim(client, [source])
        url = f"/api/v1/claims/{claim}/verification"
        result = client.post(url).raise_for_status().json()
        assert result["verification_status"] == "contradicted"
        assert any(rule["result"] == "mismatch" for rule in result["rule_results"])
        provider.invalid_quote = True
        assert client.post(url).status_code == 502
        assert client.get(url).json() == [result]


@pytest.mark.parametrize("status", ["partially_supported", "unverifiable"])
def test_qualified_semantic_results_are_preserved(tmp_path, status):
    provider = VerificationProvider(status)
    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        source = import_txt(client, "source.txt", "部分申请已经处理，数量尚未汇总。")
        claim = create_external_claim(client, [source])
        result = client.post(f"/api/v1/claims/{claim}/verification").raise_for_status().json()
        assert result["verification_status"] == status


def test_no_evidence_evaluation_does_not_require_credentials():
    assert evaluate(None, "A claim", [])[0] == "unsupported"
