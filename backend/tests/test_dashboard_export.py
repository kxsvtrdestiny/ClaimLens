import csv
import json
from io import StringIO

from fastapi.testclient import TestClient
from test_claims_api import TEXT, import_txt
from test_lineage import audit, post_version
from test_reports_api import ReportProvider

from app.main import create_app


def test_dashboard_counts_and_recent_reports(tmp_path):
    with TestClient(create_app(tmp_path, claim_provider=ReportProvider())) as client:
        assert client.get("/api/v1/dashboard").json() == {
            "material_count": 0,
            "audit_count": 0,
            "claim_count": 0,
            "pending_count": 0,
            "contradicted_count": 0,
            "recent_reports": [],
        }
        document = import_txt(client, "source.txt", TEXT)
        audit_claim = audit(client, [])
        audit_report = client.get(f"/api/v1/claims/{audit_claim}").json()["report_id"]
        generated = (
            client.post(
                "/api/v1/generations",
                json={
                    "instruction": "总结本月申请",
                    "document_ids": [document],
                },
            )
            .raise_for_status()
            .json()["report"]
        )
        summary = client.get("/api/v1/dashboard").raise_for_status().json()
        assert summary["material_count"] == summary["audit_count"] == summary["pending_count"] == 1
        assert summary["claim_count"] == 2
        assert summary["contradicted_count"] == 0
        first, second = summary["recent_reports"]
        assert (first["id"], first["kind"], first["pending_count"]) == (
            generated["report_id"],
            "generation",
            0,
        )
        assert (second["id"], second["kind"], second["pending_count"]) == (audit_report, "audit", 1)
        assert first["created_at"].endswith("Z")


def test_export_uses_current_status_and_preserves_old_evidence(tmp_path):
    with TestClient(create_app(tmp_path, claim_provider=ReportProvider())) as client:
        seed = TEXT.replace("42", "24")
        document = import_txt(client, "source.txt", TEXT)
        claim = audit(client, [document])
        report_id = client.get(f"/api/v1/claims/{claim}").json()["report_id"]
        post_version(client, document, seed).raise_for_status()
        export = f"/api/v1/reports/{report_id}/export"
        response = client.get(export + "?format=json").raise_for_status()
        assert (
            response.headers["content-disposition"]
            == f'attachment; filename="claimlens-{report_id}.json"'
        )
        assert response.headers["cache-control"] == "no-store"
        assert '\n  "report": {' in response.text
        assert '\n  "verification_history": {' in response.text
        assert TEXT in response.text
        saved = response.json()
        assert saved["report"]["claims"][0]["verification_status"] == "needs_reaudit"
        (record,) = saved["verification_history"][claim]
        assert record["verification_status"] == "supported"
        assert record["citations"][0]["evidence"]["document_version"] == 1

        spreadsheet = client.get(export + "?format=csv").raise_for_status()
        assert spreadsheet.content.startswith(b"\xef\xbb\xbf")
        (row,) = csv.DictReader(StringIO(spreadsheet.content.decode("utf-8-sig"), newline=""))
        assert row["current_status"] == "needs_reaudit"
        assert row["audit_status"] == "supported"
        assert json.loads(row["evidence"]) == [
            {
                "file": "source.txt",
                "document_id": document,
                "version": 1,
                "locator": record["citations"][0]["evidence"]["locator"],
                "quote": TEXT,
            }
        ]
        assert client.get(export + "?format=xml").status_code == 422
        assert client.get("/api/v1/reports/missing/export").status_code == 404


def test_csv_defangs_formula_like_claim_text_and_exports_pending_rows(tmp_path):
    from app.schemas.claims import DraftClaims

    class FormulaProvider(ReportProvider):
        def generate_structured(self, prompt, payload, schema):
            result = super().generate_structured(prompt, payload, schema)
            if schema is DraftClaims:
                result.claims[0].text = "=1+1"
            return result

    with TestClient(create_app(tmp_path, claim_provider=FormulaProvider())) as client:
        claim = audit(client, [])
        report = client.get(f"/api/v1/claims/{claim}").json()["report_id"]
        response = client.get(f"/api/v1/reports/{report}/export?format=csv").raise_for_status()
        (row,) = csv.DictReader(StringIO(response.content.decode("utf-8-sig")))
        assert row["claim"] == "'=1+1"
        assert row["current_status"] == "pending"
        assert row["audit_id"] == ""


def test_material_metadata_reports_current_file_size(tmp_path):
    with TestClient(create_app(tmp_path, claim_provider=ReportProvider())) as client:
        doc = import_txt(client, "source.txt", TEXT)
        item = client.get(f"/api/v1/documents/{doc}").json()
        assert item["size_bytes"] == len(TEXT.encode())
        assert item["parse_status"] == "parsed"
        changed = TEXT + "\n末尾的新记录。"
        post_version(client, doc, changed).raise_for_status()
        (material,) = client.get("/api/v1/documents").json()
        assert material["current_version"] == 2
        assert material["size_bytes"] == len(changed.encode())
