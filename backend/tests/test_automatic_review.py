import json
import time

from fastapi.testclient import TestClient
from test_claims_api import DRAFT, TEXT, TestProvider
from test_verification import VerificationProvider

from app.main import create_app
from app.providers.deepseek import ProviderError
from app.schemas.claims import DraftClaims
from app.schemas.verification import SemanticCheck
from app.services.claims import text_sections


def wait_until_finished(client, path):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        rows = client.get(path).raise_for_status().json()
        if rows and not any(row["task"] in {"queued", "running"} for row in rows):
            return rows
        time.sleep(0.1)
    raise AssertionError("Verification queue did not finish")


def test_new_review_resumes_saved_jobs_after_a_restart(tmp_path):
    with TestClient(create_app(tmp_path, claim_provider=TestProvider())) as client:
        report = (
            client.post("/api/v1/audits", json={"text": TEXT}).raise_for_status().json()["report"]
        )
        path = f"/api/v1/reports/{report['report_id']}/verification-progress"
        assert client.get(path).json()[0]["task"] == "queued"
    with TestClient(
        create_app(tmp_path, claim_provider=TestProvider(), background_verification=True)
    ) as client:
        (row,) = wait_until_finished(client, path)
        assert (row["task"], row["status"]) == ("complete", "unsupported")
        records = client.get(f"/api/v1/claims/{row['id']}/verification").json()
        assert len(records) == 1


def test_failed_semantic_job_can_be_retried_without_losing_progress(tmp_path):
    class FlakyProvider(VerificationProvider):
        available = False

        def generate_structured(self, prompt, payload, schema):
            if schema is SemanticCheck and not self.available:
                raise ProviderError("Model unavailable")
            return super().generate_structured(prompt, payload, schema)

    provider = FlakyProvider(status="contradicted")
    with TestClient(
        create_app(tmp_path, claim_provider=provider, background_verification=True)
    ) as client:
        document = (
            client.post(
                "/api/v1/documents/upload",
                files={"file": ("data.txt", "本月处理了 24 份申请。".encode())},
            )
            .raise_for_status()
            .json()["document"]
        )
        report = (
            client.post(
                "/api/v1/audits",
                json={
                    "text": TEXT,
                    "document_ids": [document["id"]],
                },
            )
            .raise_for_status()
            .json()["report"]
        )
        path = f"/api/v1/reports/{report['report_id']}/verification-progress"
        (row,) = wait_until_finished(client, path)
        assert (row["task"], row["error"], row["status"]) == (
            "failed",
            "Model unavailable",
            "pending",
        )
        provider.available = True
        client.post(path).raise_for_status()
        (row,) = wait_until_finished(client, path)
        assert (row["task"], row["status"]) == ("complete", "contradicted")
        assert len(client.get(f"/api/v1/claims/{row['id']}/verification").json()) == 1


def test_long_text_keeps_claims_in_source_order(tmp_path):
    class LongProvider(TestProvider):
        def generate_structured(self, prompt, payload, schema):
            if schema is DraftClaims:
                text = json.loads(payload)["input_text"]
                return schema.model_validate(
                    {
                        "claims": [
                            {**DRAFT, "text": line, "source_quote": line}
                            for line in text.splitlines()
                            if line.startswith("测量")
                        ]
                    }
                )
            return super().generate_structured(prompt, payload, schema)

    body = "".join(f"测量记录 {idx}。\n" + "说明文字。" * 330 + "\n" for idx in range(40))
    assert len(body) > 12000
    assert "".join(text_sections(body)) == body
    with TestClient(create_app(tmp_path, claim_provider=LongProvider())) as client:
        report = (
            client.post("/api/v1/audits", json={"text": body}).raise_for_status().json()["report"]
        )
        assert [claim["text"] for claim in report["claims"]] == [
            f"测量记录 {idx}。" for idx in range(40)
        ]
        assert (
            len(client.get(f"/api/v1/reports/{report['report_id']}/verification-progress").json())
            == 40
        )
