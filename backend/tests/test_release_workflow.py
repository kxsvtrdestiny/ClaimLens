import json
from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient
from test_automatic_review import wait_until_finished

from app.main import create_app
from app.schemas.claims import DraftClaims, SourceAssessments
from app.schemas.reports import GeneratedText
from app.schemas.verification import SemanticCheck

STEP = "开始测量前，应将温度探头固定在杯体中央。"
ORIGINAL = "保温组在 10 分钟后的平均温降为 8.4 °C。"
REVISED = ORIGINAL.replace("8.4", "6.4")
TABLE = {"table": 1, "row": 2, "column": 2, "cell_paragraph": 1}


def word_source(result):
    buffer = BytesIO()
    doc = Document()
    doc.add_paragraph(STEP)
    table = doc.add_table(rows=2, cols=2)
    for cell, text in zip(
        [cell for row in table.rows for cell in row.cells],
        ["记录类型", "原始记录", "保温组测量结果", result],
        strict=True,
    ):
        cell.text = text
    doc.save(buffer)
    return buffer.getvalue()


class ReleaseFixtureProvider:
    # Deliberately returns a weak source assessment to exercise the literal fallback.
    model = "release-fixture"

    def generate_structured(self, prompt, raw, schema):
        payload = json.loads(raw)
        if schema is GeneratedText:
            assert any(item["excerpt"] == ORIGINAL for item in payload["evidence"])
            return GeneratedText(text=ORIGINAL)
        if schema is DraftClaims:
            return schema.model_validate(
                {
                    "claims": [
                        {
                            "text": value,
                            "source_quote": value,
                            "claim_type": "measurement",
                            "entities": [],
                            "quantities": [],
                            "conditions": [],
                        }
                        for value in (STEP, ORIGINAL)
                        if value in payload["input_text"]
                    ]
                }
            )
        if schema is SourceAssessments:
            return schema.model_validate(
                {
                    "assessments": [
                        {
                            "source_type": "paraphrased",
                            "rationale": "模型替身返回无链接的分类。",
                            "evidence_ids": [],
                            "needs_human_review": True,
                        }
                        for _ in payload
                    ]
                }
            )
        assert schema is SemanticCheck
        text = payload["claim"]
        cited = REVISED if REVISED in payload["evidence"].values() and text == ORIGINAL else text
        return SemanticCheck(
            status="supported" if cited == text else "contradicted",
            reason="模拟核验回复，使用真实检索返回的片段。",
            citations=[
                {"evidence_id": id_, "quote": item}
                for id_, item in payload["evidence"].items()
                if item == cited
            ],
        )


def test_release_workflow_retains_word_positions_and_versioned_history(tmp_path):
    provider = ReleaseFixtureProvider()
    with TestClient(
        create_app(tmp_path, claim_provider=provider, background_verification=True)
    ) as client:
        document = (
            client.post(
                "/api/v1/documents/upload",
                files={
                    "file": ("参照.docx", word_source(ORIGINAL)),
                },
            )
            .raise_for_status()
            .json()["document"]
        )
        material_url = f"/api/v1/documents/{document['id']}"
        audit = (
            client.post(
                "/api/v1/audits",
                json={
                    "text": STEP + "\n" + ORIGINAL,
                    "document_ids": [document["id"]],
                },
            )
            .raise_for_status()
            .json()["report"]
        )
        generation = (
            client.post(
                "/api/v1/generations",
                json={
                    "instruction": "总结保温组温降",
                    "document_ids": [document["id"]],
                },
            )
            .raise_for_status()
            .json()["report"]
        )
        assert generation["text"] == ORIGINAL

        audit_url = f"/api/v1/reports/{audit['report_id']}"
        progress = audit_url + "/verification-progress"
        wait_until_finished(client, progress)
        wait_until_finished(
            client, f"/api/v1/reports/{generation['report_id']}/verification-progress"
        )
        step, value = client.get(audit_url).raise_for_status().json()["claims"]
        assert step["verification_status"] == value["verification_status"] == "supported"
        assert step["relations"][0]["evidence"]["locator"] == {"paragraph": 1}
        assert value["relations"][0]["evidence"]["locator"] == TABLE
        assert step["source_type"] == value["source_type"] == "direct"
        claim = value["id"]

        change = (
            client.post(
                material_url + "/versions",
                files={
                    "file": ("修订.docx", word_source(REVISED)),
                },
            )
            .raise_for_status()
            .json()
        )
        assert [item["kind"] for item in change["changes"]] == ["modified"]
        assert {item["claim"]["id"] for item in change["affected"]} == {
            claim,
            generation["claims"][0]["id"],
        }
        client.post(progress).raise_for_status()
        statuses = {item["id"]: item["status"] for item in wait_until_finished(client, progress)}
        assert statuses == {step["id"]: "supported", claim: "contradicted"}

    with TestClient(create_app(tmp_path, claim_provider=provider)) as client:
        snapshot = client.get(audit_url + "/export?format=json").raise_for_status()
        history = snapshot.json()["verification_history"][claim]
        assert [item["verification_status"] for item in history] == ["contradicted", "supported"]
        assert [item["citations"][0]["evidence"]["document_version"] for item in history] == [2, 1]
        assert [item["citations"][0]["quote"] for item in history] == [REVISED, ORIGINAL]
        assert '\n  "report"' in snapshot.text
        csv = client.get(audit_url + "/export?format=csv").raise_for_status()
        assert csv.content.startswith(b"\xef\xbb\xbf")
        assert REVISED in csv.text and ORIGINAL in csv.text
