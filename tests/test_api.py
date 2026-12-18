"""The API, with a fake pipeline so no API credit is used."""
from fastapi.testclient import TestClient

from app import api
from app.config import settings
from tests.test_agent import ScriptedClient, build, honest_script
from app import agent

client = TestClient(api.app)


def seed(tmp_path, monkeypatch, kinds=("none", "price_mismatch")):
    """Review one invoice of each kind with the scripted agent; return their ids."""
    rows, load = build(tmp_path, monkeypatch)
    ids = {}
    for kind in kinds:
        row = next(r for r in rows if r["expected_exception"] == kind)
        ids[kind] = agent.review_invoice(load(row), client=ScriptedClient(honest_script(kind == "none"))).invoice_id
    return ids, rows, load


def test_health():
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}


def test_queue_detail_and_approve_flow(tmp_path, monkeypatch):
    ids, _, _ = seed(tmp_path, monkeypatch)
    queue = client.get("/invoices", params={"status": "needs_review"}).json()
    flagged = next(i for i in queue if i["invoice_id"] == ids["price_mismatch"])
    assert flagged["open_exceptions"] >= 1

    detail = client.get(f"/invoices/{ids['price_mismatch']}").json()
    assert any(e["type"] == "price_mismatch" for e in detail["exceptions"])
    assert detail["proposed_journal"] and detail["audit_trail"]

    r = client.post(f"/invoices/{ids['price_mismatch']}/approve", json={"approver": "narmada"})
    assert r.status_code == 409 and "note" in r.json()["detail"]
    r = client.post(f"/invoices/{ids['price_mismatch']}/approve",
                    json={"approver": "narmada", "note": "Vendor confirmed price"})
    assert r.status_code == 200 and r.json()["status"] == "posted"
    assert client.get(f"/invoices/{ids['price_mismatch']}").json()["posted_journal"]

    r = client.post(f"/invoices/{ids['none']}/reject", json={"approver": "narmada", "reason": "Wrong cost center"})
    assert r.json()["status"] == "rejected"

    dash = client.get("/dashboard").json()
    assert dash["invoices_by_status"]["posted"] >= 1 and "price_mismatch" in dash["exceptions_by_type"]


def test_bad_requests(tmp_path, monkeypatch):
    seed(tmp_path, monkeypatch, kinds=("none",))
    assert client.get("/invoices/999999").status_code == 404
    assert client.post("/invoices/999999/approve", json={"approver": "n"}).status_code == 404
    assert client.post("/invoices/1/approve", json={"approver": ""}).status_code == 422
    assert client.get("/invoices", params={"status": "paid"}).status_code == 422


def test_upload_checks_and_runs_pipeline(tmp_path, monkeypatch):
    ids, rows, load = seed(tmp_path, monkeypatch, kinds=("none",))
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    monkeypatch.setattr(api, "UPLOAD_DIR", tmp_path / "uploads")
    row = next(r for r in rows if r["expected_exception"] == "none")

    def fake_pipeline(path):
        return agent.review_invoice(load(row), pdf_path=str(path), client=ScriptedClient(honest_script(True)))
    monkeypatch.setattr(api, "process_invoice", fake_pipeline)

    r = client.post("/invoices", files={"file": ("x.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 415  # content is checked, not the file name

    pdf = (tmp_path / f"{row['invoice_file']}.pdf").read_bytes()
    r = client.post("/invoices", files={"file": ("../../etc/evil.pdf", pdf, "application/pdf")})
    assert r.status_code == 201 and r.json()["status"] == "ready"
    saved = list((tmp_path / "uploads").glob("*.pdf"))
    assert len(saved) == 1 and "evil" not in saved[0].name  # uploaded file name is never used
    assert client.get(f"/invoices/{r.json()['invoice_id']}/pdf").status_code == 200


def test_demo_limit_and_dashboard_split(tmp_path, monkeypatch):
    seed(tmp_path, monkeypatch)
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    dash = client.get("/dashboard").json()
    assert "agent_concern" not in dash["exceptions_by_type"] and dash["agent_concerns"] >= 1
    assert dash["uploads_today"] == 2  # the two invoices seeded above

    monkeypatch.setattr(settings, "demo_daily_upload_limit", 2)
    r = client.post("/invoices", files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")})
    assert r.status_code == 429 and "limit" in r.json()["detail"]
