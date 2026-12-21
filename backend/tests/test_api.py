"""End-to-end API tests against the real configured database.

Each run registers a throw-away user with a unique email and deletes it at the end
(ON DELETE CASCADE removes everything it created), so no other data is touched.
"""
import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.sample_statement import build_statement_csv

PASSWORD = "S3cure-pass-phrase"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _register(client, tag="a"):
    email = f"test-{tag}-{uuid.uuid4().hex[:10]}@worthly-test.example"
    r = client.post("/api/v1/auth/register", json={"email": email, "name": "Test User", "password": PASSWORD})
    assert r.status_code == 201, r.text
    return email, {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def user(client):
    email, headers = _register(client, "main")
    yield email, headers
    assert client.post("/api/v1/settings/delete-account", json={"password": PASSWORD}, headers=headers).status_code == 204


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["database"] == "connected"


def test_auth_required_and_login(client, user):
    email, headers = user
    assert client.get("/api/v1/subscriptions").status_code == 401
    assert client.get("/api/v1/dashboard", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password"}).status_code == 401
    ok = client.post("/api/v1/auth/login", json={"email": email.upper(), "password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["user"]["email"] == email
    dup = client.post("/api/v1/auth/register", json={"email": email, "name": "X", "password": PASSWORD})
    assert dup.status_code == 409
    assert client.post("/api/v1/auth/register", json={"email": "bad", "name": "X", "password": "short"}).status_code == 422


def test_subscription_crud(client, user):
    _, h = user
    body = {"name": "Notion", "category": "Cloud & Software", "amount": "240.00", "billing_cycle": "yearly",
            "next_renewal": (date.today() + timedelta(days=10)).isoformat()}
    r = client.post("/api/v1/subscriptions", json=body, headers=h)
    assert r.status_code == 201, r.text
    sub = r.json()
    assert sub["monthly_cost"] == 20.0 and sub["annual_cost"] == 240.0
    sid = sub["id"]
    assert client.get("/api/v1/subscriptions?q=noti", headers=h).json()[0]["id"] == sid
    assert client.get("/api/v1/subscriptions?status=paused", headers=h).json() == []
    p = client.patch(f"/api/v1/subscriptions/{sid}", json={"status": "paused", "amount": "300.00"}, headers=h)
    assert p.status_code == 200 and p.json()["status"] == "paused" and p.json()["previous_amount"] == 240.0
    assert client.post("/api/v1/subscriptions", json={**body, "amount": "-1"}, headers=h).status_code == 422
    assert client.post("/api/v1/subscriptions", json={**body, "billing_cycle": "daily"}, headers=h).status_code == 422
    assert client.delete(f"/api/v1/subscriptions/{sid}", headers=h).status_code == 204
    assert client.get(f"/api/v1/subscriptions/{sid}", headers=h).status_code == 404


def test_data_isolation_between_users(client, user):
    _, h1 = user
    sid = client.post("/api/v1/subscriptions", json={"name": "Private", "amount": "10"}, headers=h1).json()["id"]
    gid = client.post("/api/v1/goals", json={"name": "Secret goal", "target_amount": "100"}, headers=h1).json()["id"]
    email2, h2 = _register(client, "other")
    try:
        assert client.get(f"/api/v1/subscriptions/{sid}", headers=h2).status_code == 404
        assert client.patch(f"/api/v1/subscriptions/{sid}", json={"name": "Hacked"}, headers=h2).status_code == 404
        assert client.delete(f"/api/v1/subscriptions/{sid}", headers=h2).status_code == 404
        assert client.get(f"/api/v1/goals/{gid}", headers=h2).status_code == 404
        assert client.post("/api/v1/usage", json={"subscription_id": sid, "used_on": date.today().isoformat()}, headers=h2).status_code == 404
        assert client.get("/api/v1/subscriptions", headers=h2).json() == []
    finally:
        client.post("/api/v1/settings/delete-account", json={"password": PASSWORD}, headers=h2)
    client.delete(f"/api/v1/subscriptions/{sid}", headers=h1)
    client.delete(f"/api/v1/goals/{gid}", headers=h1)


def test_goals_flow(client, user):
    _, h = user
    target = (date.today() + timedelta(days=300)).isoformat()
    r = client.post("/api/v1/goals", json={"name": "Laptop", "target_amount": "60000", "current_amount": "6000", "target_date": target}, headers=h)
    assert r.status_code == 201, r.text
    g = r.json()
    assert g["progress_percent"] == 10.0 and g["remaining_amount"] == 54000 and g["suggested_monthly_saving"] > 0
    c = client.post(f"/api/v1/goals/{g['id']}/contribute", json={"amount": "6000"}, headers=h).json()
    assert c["current_amount"] == 12000 and c["progress_percent"] == 20.0
    u = client.patch(f"/api/v1/goals/{g['id']}", json={"clear_target_date": True, "name": "Gaming laptop"}, headers=h).json()
    assert u["target_date"] is None and u["name"] == "Gaming laptop" and u["suggested_monthly_saving"] is None
    assert client.post("/api/v1/goals", json={"name": "x", "target_amount": "0"}, headers=h).status_code == 422
    assert client.delete(f"/api/v1/goals/{g['id']}", headers=h).status_code == 204


def test_csv_import_detection_insights_dashboard(client, user):
    _, h = user
    csv_bytes = build_statement_csv().encode()
    files = lambda: {"file": ("statement.csv", csv_bytes, "text/csv")}  # noqa: E731

    pv = client.post("/api/v1/import/preview", files=files(), headers=h)
    assert pv.status_code == 200, pv.text
    p = pv.json()
    assert p["mapping"]["date"] == "Date" and p["valid_rows"] > 50 and p["skipped_income_rows"] >= 6 and len(p["preview"]) == 25
    assert client.get("/api/v1/transactions", headers=h).json()["total"] == 0  # preview stores nothing

    imp = client.post("/api/v1/import", files=files(), headers=h)
    assert imp.status_code == 201, imp.text
    first = imp.json()
    assert first["imported_rows"] == p["valid_rows"] and first["duplicate_rows"] == 0 and first["detected_subscriptions"] >= 5

    again = client.post("/api/v1/import", files=files(), headers=h).json()  # re-import: all duplicates
    assert again["imported_rows"] == 0 and again["duplicate_rows"] == p["valid_rows"]
    assert client.get("/api/v1/transactions", headers=h).json()["total"] == p["valid_rows"]

    subs = {s["name"]: s for s in client.get("/api/v1/subscriptions", headers=h).json()}
    assert {"Netflix", "Spotify", "YouTube Premium"} <= set(subs)
    assert "Swiggy Order" not in subs and "Starbucks Coffee" not in subs
    assert subs["Netflix"]["source"] == "detected" and subs["Netflix"]["previous_amount"] == 649.0
    assert subs["Netflix"]["detection_reason"]

    # usage drives waste insights; record usage for Spotify only -> Netflix has none tracked so no "unused" claim
    sp = subs["Spotify"]["id"]
    for i in range(5):
        assert client.post("/api/v1/usage", json={"subscription_id": sp, "used_on": (date.today() - timedelta(days=i)).isoformat(), "quantity": 2}, headers=h).status_code == 201
    stats = {s["name"]: s for s in client.get("/api/v1/usage/stats", headers=h).json()}
    assert stats["Spotify"]["uses_last_30_days"] == 10 and stats["Spotify"]["cost_per_use"] == pytest.approx(11.9)
    assert stats["Netflix"]["tracked"] is False
    future = client.post("/api/v1/usage", json={"subscription_id": sp, "used_on": (date.today() + timedelta(days=2)).isoformat()}, headers=h)
    assert future.status_code == 422

    ins = client.post("/api/v1/insights/refresh", headers=h).json()
    kinds = {i["kind"] for i in ins}
    assert "price_increase" in kinds
    assert not any(i["kind"] == "unused" and i["title"].startswith("Netflix") for i in ins)
    assert all(i["explanation"] and i["method"] for i in ins)

    d = client.get("/api/v1/dashboard", headers=h).json()
    assert d["active_count"] >= 5 and d["monthly_spend"] > 0 and d["annual_spend"] == pytest.approx(d["monthly_spend"] * 12, rel=0.01)
    assert d["category_breakdown"] and d["recently_detected"] and d["spending_trend"]
    assert d["upcoming_renewals"]

    history = client.get("/api/v1/import/history", headers=h).json()
    assert len(history) == 2

    bad = client.post("/api/v1/import", files={"file": ("x.csv", b"foo,bar\n1,2\n", "text/csv")}, headers=h)
    assert bad.status_code == 422
    empty = client.post("/api/v1/import/preview", files={"file": ("x.csv", b"", "text/csv")}, headers=h)
    assert empty.status_code == 422


def test_settings_privacy_and_account(client):
    email, h = _register(client, "settings")
    pr = client.patch("/api/v1/settings/preferences", json={"currency": "usd", "monthly_budget": "500", "renewal_reminder_days": 3}, headers=h).json()
    assert pr["currency"] == "USD" and pr["monthly_budget"] == 500 and pr["renewal_reminder_days"] == 3
    assert client.patch("/api/v1/settings/preferences", json={"currency": "DOLLARS"}, headers=h).status_code == 422
    assert client.patch("/api/v1/settings/profile", json={"name": "New Name"}, headers=h).json()["name"] == "New Name"
    assert client.post("/api/v1/settings/password", json={"current_password": "nope-nope", "new_password": "another-strong-pass"}, headers=h).status_code == 400
    assert client.post("/api/v1/settings/password", json={"current_password": PASSWORD, "new_password": "another-strong-pass"}, headers=h).status_code == 204
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "another-strong-pass"}).status_code == 200
    exp = client.get("/api/v1/settings/export", headers=h).json()
    assert exp["profile"]["email"] == email and "transactions" in exp
    assert client.post("/api/v1/settings/delete-account", json={"password": "wrong-wrong"}, headers=h).status_code == 400
    assert client.post("/api/v1/settings/delete-account", json={"password": "another-strong-pass"}, headers=h).status_code == 204
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401
