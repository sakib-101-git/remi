"""Bad input must come back as a readable 4xx, never a 500 (these all crashed the server before)."""
import pytest
from fastapi.testclient import TestClient

from app import validation
from app.agent import tools
from app.main import app
from app.services.context import DomainError


@pytest.fixture()
def client(engine):
    with TestClient(app, raise_server_exceptions=False) as c:
        c.get("/api/session")
        yield c


@pytest.mark.parametrize(
    "path,body",
    [
        ("/api/budgets", {"category": "food", "monthly_limit": "abc"}),
        ("/api/budgets", {"category": "food", "monthly_limit": "NaN"}),
        ("/api/budgets", {"category": "food", "monthly_limit": "-5"}),
        ("/api/budgets", {"category": "food", "monthly_limit": "100", "currency": "XYZ"}),
        ("/api/quotes", {"send_currency": "GBP", "receive_currency": "BDT", "amount": "abc"}),
        ("/api/quotes", {"send_currency": "GBP", "receive_currency": "BDT", "amount": "Infinity"}),
        ("/api/quotes", {"send_currency": "GBP", "receive_currency": "BDT", "amount": "1e400"}),
        ("/api/quotes", {"send_currency": "GBP", "receive_currency": "BDT", "amount": "0"}),
        ("/api/quotes", {"send_currency": "XXX", "receive_currency": "BDT", "amount": "100"}),
        ("/api/quotes", {"send_currency": "GBP", "receive_currency": "BDT", "amount": "100", "deadline": "soon"}),
        ("/api/sandbox/tick", {"steps": 1, "shock_currency": "GBP", "shock_pct": "abc"}),
        ("/api/sandbox/tick", {"steps": 1, "shock_currency": "ZZZ", "shock_pct": "0.01"}),
        ("/api/sandbox/inject-remittance", {"amount": "abc"}),
        ("/api/sandbox/inject-remittance", {"amount": "-50"}),
        ("/api/settings/limits", {"changes": {"daily_max_usd": "abc"}}),
    ],
)
def test_bad_input_is_a_400_not_a_crash(client, path, body):
    r = client.post(path, json=body)
    assert r.status_code == 400, r.text
    assert r.json()["error"]


def test_valid_quote_still_works(client):
    r = client.post("/api/quotes", json={"send_currency": "gbp", "receive_currency": "BDT", "amount": "1,000"})
    assert r.status_code == 200
    assert r.json()["recommended"]["send_currency"] == "GBP"


def test_transactions_limit_is_bounded(client):
    assert client.get("/api/transactions?limit=-1").status_code == 422
    assert client.get("/api/transactions?limit=100000").status_code == 422
    assert client.get("/api/transactions?limit=200").status_code == 200


@pytest.mark.parametrize("path", ["/api/does-not-exist", "/api/actions/x/y/z", "/api"])
def test_unknown_api_path_is_json_404_not_the_web_page(client, path):
    r = client.get(path)
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")


def test_validation_helpers():
    assert validation.amount("£1,250.50") == validation.D("1250.50")
    assert validation.currency("pounds") == "GBP"
    assert validation.day_label("2026-12-17T09:00:00+00:00") == "Thu 17 Dec"
    assert validation.day_label("2027-01-03") == "Sun 3 Jan"
    for bad in ("NaN", "sNaN", "-Infinity", "", "1e400"):
        with pytest.raises(DomainError):
            validation.amount(bad)


def test_agent_tools_reject_non_finite_amounts():
    with pytest.raises(DomainError):
        tools._dec("NaN")


def test_quote_tool_gives_the_model_ready_made_date_labels(ctx):
    out = tools.run_tool(ctx, "get_remittance_quotes", {"amount": "9250", "amount_currency": "GBP", "recipient": "Northbridge"}, allowed=set(tools.REGISTRY))
    rec = out.data["recommended"]
    assert rec["arrives_by"] == validation.day_label(rec["arrival_latest"])
    assert out.data["deadline_label"] == validation.day_label(out.data["deadline"])
