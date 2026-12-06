import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.claims import DraftClaims, SourceAssessments
from app.schemas.verification import SemanticCheck

FIXTURES = Path(__file__).resolve().parents[2] / "examples" / "experiment-audit"
DIRECT = "环境温度为22°C。"
PARAPHRASE = "两组每次都用了 200 mL 水。"
WRONG = "保温组在 10 分钟后的平均温降为 6.4 °C。"
UNSUPPORTED = "使用杯套可使饮水量增加 30%。"
METHOD = "实验条件：两组均使用 200 mL 水，初始水温为 60 °C。"
RESULT = "保温组在 10 分钟后的平均温降为 8.4 °C。"


class ExperimentProvider:
    # Fixed responses test the pipeline without claiming live model accuracy.
    model = "fixture-model"

    def generate_structured(self, _prompt, raw, schema):
        payload = json.loads(raw)
        if schema is DraftClaims:
            quotes = [DIRECT, PARAPHRASE, WRONG, UNSUPPORTED]
            assert all(quote in payload["input_text"] for quote in quotes)
            return DraftClaims.model_validate(
                {
                    "claims": [
                        {
                            "text": quote,
                            "source_quote": quote,
                            "claim_type": "measurement",
                            "entities": [],
                            "quantities": [],
                            "conditions": [],
                        }
                        for quote in quotes
                    ]
                }
            )
        if schema is SourceAssessments:
            assessments = []
            for item in payload:
                ids = [
                    candidate["id"]
                    for candidate in item["candidates"]
                    if item["claim"] == PARAPHRASE and candidate["text"] == METHOD
                ]
                if item["claim"] == PARAPHRASE:
                    assert ids, "BM25 must retrieve the original method for the paraphrase"
                assessments.append(
                    {
                        "source_type": "paraphrased" if ids else "model_generated",
                        "rationale": "实验条件段落记载了两组的用水量。"
                        if ids
                        else "由测试检查引用。",
                        "evidence_ids": ids,
                        "needs_human_review": not ids,
                    }
                )
            return SourceAssessments.model_validate({"assessments": assessments})
        assert schema is SemanticCheck
        if payload["claim"] == WRONG:
            cited = [
                {"evidence_id": id_, "quote": source}
                for id_, source in payload["evidence"].items()
                if source == RESULT
            ]
            assert cited, "BM25 must retrieve the correct group, duration and temperature drop"
            return SemanticCheck(
                status="contradicted", reason="10 分钟平均温降为 8.4 °C。", citations=cited
            )
        assert payload["claim"] == UNSUPPORTED
        return SemanticCheck(status="unsupported", reason="原始材料没有测量饮水量。", citations=[])


def upload(client, name):
    return (
        client.post(
            "/api/v1/documents/upload", files={"file": (name, (FIXTURES / name).read_bytes())}
        )
        .raise_for_status()
        .json()["document"]["id"]
    )


def test_experiment_report_traces_sources_and_exposes_wrong_or_missing_data(tmp_path):
    with TestClient(create_app(tmp_path, claim_provider=ExperimentProvider())) as client:
        doc = upload(client, "原始实验记录.docx")
        csv = upload(client, "测量记录.csv")
        for id_, locator in (
            (doc, {"table": 1, "row": 2, "column": 3, "cell_paragraph": 1}),
            (csv, {"row": 3, "column": "温降", "column_index": 5, "sheet": None}),
        ):
            evidence = client.get(f"/api/v1/documents/{id_}/evidence").raise_for_status().json()
            assert any(
                item["content"] == "8.4 °C" and item["locator"] == locator for item in evidence
            )

        name = "待审查实验报告.docx"
        response = client.post(
            "/api/v1/audits/import",
            data={"document_ids": [doc, csv]},
            files={"file": (name, (FIXTURES / name).read_bytes())},
        )
        assert response.status_code == 201, response.text
        report = response.json()["report"]
        claims = {claim["text"]: claim for claim in report["claims"]}
        assert claims[DIRECT]["source_type"] == "direct"
        assert claims[DIRECT]["verification_status"] == "pending"
        assert claims[DIRECT]["relations"][0]["evidence"]["locator"]["paragraph"] == 3
        paraphrase = claims[PARAPHRASE]["relations"][0]["evidence"]
        assert paraphrase["document_id"] == doc
        assert paraphrase["locator"]["paragraph"] == 2
        assert paraphrase["content"] == METHOD

        wrong = (
            client.post(f"/api/v1/claims/{claims[WRONG]['id']}/verification")
            .raise_for_status()
            .json()
        )
        assert wrong["verification_status"] == "contradicted"
        assert wrong["citations"][0]["quote"] == RESULT
        assert any(
            rule["kind"] == "number" and rule["expected"] == "6.4" and rule["observed"] == "8.4"
            for rule in wrong["rule_results"]
        )
        unsupported = (
            client.post(f"/api/v1/claims/{claims[UNSUPPORTED]['id']}/verification")
            .raise_for_status()
            .json()
        )
        assert unsupported["verification_status"] == "unsupported"
        assert unsupported["citations"] == []
