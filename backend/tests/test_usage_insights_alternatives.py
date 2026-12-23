"""Usage tracking, data-driven insights, alternatives, savings de-duplication and isolation.

API tests hit the real configured DB with throw-away users that are deleted at the end.
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.insights import savings_breakdown
from app.services.usage import billing_period

PASSWORD = "S3cure-pass-phrase"
TODAY = date.today()
iso = lambda d: d.isoformat()  # noqa: E731


# ---------- pure unit tests ----------

def _sub(**kw):
    base = dict(status="active", billing_cycle="monthly", next_renewal=None)
    return SimpleNamespace(**{**base, **kw})


def test_billing_period_anchored_on_renewal_and_contiguous():
    sub = _sub(next_renewal=date(2026, 7, 15))
    today = date(2026, 7, 1)
    s0, e0, anchored = billing_period(sub, 0, today)
    assert anchored and (s0, e0) == (date(2026, 6, 15), date(2026, 7, 14))
    s1, e1, _ = billing_period(sub, -1, today)
    assert (s1, e1) == (date(2026, 5, 15), date(2026, 6, 14)) and e1 + timedelta(days=1) == s0


def test_billing_period_other_cycles_and_fallback():
    s, e, _ = billing_period(_sub(billing_cycle="weekly", next_renewal=date(2026, 7, 8)), 0, date(2026, 7, 1))
    assert (s, e) == (date(2026, 7, 1), date(2026, 7, 7))
    s, e, _ = billing_period(_sub(billing_cycle="yearly", next_renewal=date(2027, 3, 1)), 0, date(2026, 7, 1))
    assert (s, e) == (date(2026, 3, 1), date(2027, 2, 28))
    s, e, anchored = billing_period(_sub(), 0, date(2026, 7, 20))  # no renewal -> calendar month
    assert not anchored and (s, e) == (date(2026, 7, 1), date(2026, 7, 31))
    s, e, _ = billing_period(_sub(), -1, date(2026, 7, 20))
    assert (s, e) == (date(2026, 6, 1), date(2026, 6, 30))


def _ins(kind, sub_id, savings, basis="your_data", conf=0.8, ids=None, key=None):
    return SimpleNamespace(status="active", kind=kind, subscription_id=sub_id, monthly_savings=Decimal(savings),
                           confidence=Decimal(str(conf)), dedupe_key=key or f"{kind}:{sub_id}",
                           data={"savings_basis": basis, **({"subscription_ids": ids} if ids else {})})


def test_savings_never_double_counted():
    unused = _ins("unused", 1, 500)
    overlap_hits_counted_sub = _ins("overlap", None, 500, conf=0.9, ids=[1, 2])  # contains sub 1 -> must be skipped
    low_est = _ins("low_value", 1, 250, basis="estimate")  # sub 1 already verified -> estimate ignored
    low_est_other = _ins("low_value", 3, 100, basis="estimate")
    b = savings_breakdown([unused, overlap_hits_counted_sub, low_est, low_est_other])
    assert b["verified_monthly"] == 500 and b["estimated_monthly"] == 100
    only_group = savings_breakdown([_ins("overlap", None, 300, conf=0.9, ids=[5, 6])])
    assert only_group["verified_monthly"] == 300  # counted once when no member is otherwise counted
    assert savings_breakdown([_ins("overlap", None, 300, conf=0.45, ids=[5, 6])])["verified_monthly"] == 0  # low confidence
    assert savings_breakdown([_ins("price_increase", 1, 50), _ins("anomaly", None, 50)])["verified_monthly"] == 0


# ---------- API tests ----------

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _user(client, tag):
    r = client.post("/api/v1/auth/register", json={"email": f"test-{tag}-{uuid.uuid4().hex[:10]}@worthly-test.example", "name": "T", "password": PASSWORD})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def h(client):
    headers = _user(client, "uia")
    yield headers
    client.post("/api/v1/settings/delete-account", json={"password": PASSWORD}, headers=headers)


def _sub_body(name, amount, category="Entertainment", **kw):
    return {"name": name, "category": category, "amount": str(amount), "billing_cycle": "monthly",
            "start_date": iso(TODAY - timedelta(days=120)), **kw}


def _mk_sub(client, h, name, amount, **kw):
    r = client.post("/api/v1/subscriptions", json=_sub_body(name, amount, **kw), headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _log(client, h, sub_id, days_ago, **kw):
    r = client.post("/api/v1/usage", json={"subscription_id": sub_id, "used_on": iso(TODAY - timedelta(days=days_ago)), **kw}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_empty_user_gets_honest_empty_states(client):
    h = _user(client, "empty")
    try:
        assert client.get("/api/v1/insights", headers=h).json() == []
        st = client.get("/api/v1/insights/status", headers=h).json()
        assert st["transactions"] == 0 and all(not c["ready"] for c in st["checks"] if c["key"] != "x")
        assert any("won't guess" in c["detail"] for c in st["checks"] if c["key"] == "usage")
        alt = client.get("/api/v1/alternatives", headers=h).json()
        assert alt["items"] == [] and alt["active_subscriptions"] == 0 and alt["summary"]["verified_monthly"] == 0
    finally:
        client.post("/api/v1/settings/delete-account", json={"password": PASSWORD}, headers=h)


def test_usage_period_duration_and_costs(client, h):
    renewal = TODAY + timedelta(days=10)
    sid = _mk_sub(client, h, "Streamly", 600, next_renewal=iso(renewal))
    docs = _mk_sub(client, h, "Cloud Notes", 100, category="Cloud & Software")
    start = renewal - timedelta(days=0)  # placeholder to keep intent obvious
    p = client.get(f"/api/v1/usage/period/{sid}", headers=h).json()
    assert p["anchored_on_renewal"] and p["in_progress"] and p["metric"] == "time"
    assert p["period_end"] == iso(renewal - timedelta(days=1))
    pstart = date.fromisoformat(p["period_start"])
    assert (date.fromisoformat(p["period_end"]) - pstart).days in (27, 28, 29, 30)
    assert p["usage_days"] == 0 and p["cost_per_usage_day"] is None and p["cost_per_hour"] is None

    # three usage days inside the current period: 60 min, 30 min, and one without a duration
    inside = [(TODAY - timedelta(days=d)) for d in (1, 2, 3)]
    assert all(d >= pstart for d in inside)
    _log(client, h, sid, 1, duration_minutes=60)
    _log(client, h, sid, 2, duration_minutes=30, note="evening")
    _log(client, h, sid, 3)
    p = client.get(f"/api/v1/usage/period/{sid}", headers=h).json()
    assert p["usage_days"] == 3 and p["total_uses"] == 3 and p["total_hours"] == 1.5
    assert p["cost_per_usage_day"] == 200.0 and p["cost_per_hour"] == 400.0
    assert {d["minutes"] for d in p["days"]} == {60, 30, 0} and len(p["records"]) == 3

    prev = client.get(f"/api/v1/usage/period/{sid}?offset=-1", headers=h).json()
    assert prev["period_end"] == iso(pstart - timedelta(days=1)) and prev["usage_days"] == 0 and not prev["in_progress"]
    assert client.get(f"/api/v1/usage/period/{sid}?offset=1", headers=h).status_code == 422

    # days-only service: no duration expectations, cost per usage day only
    assert client.get(f"/api/v1/usage/period/{docs}", headers=h).json()["metric"] == "days"
    _log(client, h, docs, 1)
    _log(client, h, docs, 1)  # two uses on one day = one usage day
    d = client.get(f"/api/v1/usage/period/{docs}", headers=h).json()
    assert d["usage_days"] == 1 and d["total_uses"] == 2 and d["cost_per_usage_day"] == 100.0 and d["cost_per_hour"] is None

    stats = {s["name"]: s for s in client.get("/api/v1/usage/stats", headers=h).json()}
    assert stats["Streamly"]["usage_days_last_30"] == 3 and stats["Streamly"]["hours_last_30_days"] == 1.5
    assert stats["Streamly"]["cost_per_hour"] == 400.0 and stats["Cloud Notes"]["metric"] == "days"


def test_usage_edit_delete_validation(client, h):
    sid = _mk_sub(client, h, "Editable", 90)
    rec = _log(client, h, sid, 2, duration_minutes=45)
    assert rec["duration_minutes"] == 45
    u = client.patch(f"/api/v1/usage/{rec['id']}", json={"duration_minutes": 90, "note": "long"}, headers=h).json()
    assert u["duration_minutes"] == 90 and u["note"] == "long"
    u = client.patch(f"/api/v1/usage/{rec['id']}", json={"clear_duration": True, "quantity": 3}, headers=h).json()
    assert u["duration_minutes"] is None and u["quantity"] == 3
    assert client.patch(f"/api/v1/usage/{rec['id']}", json={"used_on": iso(TODAY + timedelta(days=1))}, headers=h).status_code == 422
    assert client.patch(f"/api/v1/usage/{rec['id']}", json={"duration_minutes": 0}, headers=h).status_code == 422
    assert client.patch(f"/api/v1/usage/{rec['id']}", json={"duration_minutes": 5000}, headers=h).status_code == 422
    assert client.post("/api/v1/usage", json={"subscription_id": sid, "used_on": iso(TODAY), "duration_minutes": -5}, headers=h).status_code == 422
    assert client.delete(f"/api/v1/usage/{rec['id']}", headers=h).status_code == 204
    assert client.delete(f"/api/v1/usage/{rec['id']}", headers=h).status_code == 404
    assert client.post("/api/v1/usage", json={"subscription_id": 99999999, "used_on": iso(TODAY)}, headers=h).status_code == 404


def test_usage_and_alternatives_isolation(client, h):
    sid = _mk_sub(client, h, "Mine Only", 250)
    rec = _log(client, h, sid, 1, duration_minutes=20)
    other = _user(client, "other")
    try:
        assert client.get(f"/api/v1/usage/period/{sid}", headers=other).status_code == 404
        assert client.patch(f"/api/v1/usage/{rec['id']}", json={"quantity": 9}, headers=other).status_code == 404
        assert client.delete(f"/api/v1/usage/{rec['id']}", headers=other).status_code == 404
        assert client.post("/api/v1/usage", json={"subscription_id": sid, "used_on": iso(TODAY)}, headers=other).status_code == 404
        assert client.get("/api/v1/usage", headers=other).json() == []
        assert client.get("/api/v1/usage/stats", headers=other).json() == []
        assert client.get("/api/v1/alternatives", headers=other).json()["items"] == []
        assert client.get("/api/v1/insights", headers=other).json() == []
        assert client.get(f"/api/v1/usage/period/{sid}", headers={}).status_code == 401
    finally:
        client.post("/api/v1/settings/delete-account", json={"password": PASSWORD}, headers=other)
    assert client.get(f"/api/v1/usage/period/{sid}", headers=h).json()["usage_days"] >= 1  # still intact


def test_insights_recompute_automatically_and_alternatives_savings(client):
    h = _user(client, "flow")
    try:
        # A: Entertainment 500/mo, tracked, last used 40 days ago -> UNUSED (verified saving 500)
        a = _mk_sub(client, h, "Watchbox", 500)
        r = _log(client, h, a, 40)
        ins = client.get("/api/v1/insights", headers=h).json()  # NO manual refresh: usage POST recomputed it
        unused = [i for i in ins if i["kind"] == "unused" and i["subscription_id"] == a]
        assert len(unused) == 1
        d = unused[0]["data"]
        assert d["action"] and d["savings_basis"] == "your_data" and any(x["label"] == "Uses in last 30 days" and x["value"] == "0" for x in d["supporting"])
        assert all(i["explanation"] and i["method"] and i["data"]["action"] and i["data"]["supporting"] for i in ins)

        # C: Entertainment 400/mo with ONE recent use -> LOW VALUE (estimated 200), also overlaps with A
        c = _mk_sub(client, h, "Spotify", 400, category="Music")
        _log(client, h, c, 2)
        # B: untracked, cheap, no problem -> must not appear in alternatives
        b = _mk_sub(client, h, "Quiet Tool", 50, category="Other")
        # E: heavily used -> no alternatives card
        e = _mk_sub(client, h, "Daily Driver", 300, category="Education")
        for d_ in range(1, 12):
            _log(client, h, e, d_)

        alt = client.get("/api/v1/alternatives", headers=h).json()
        names = {i["name"]: i for i in alt["items"]}
        assert "Watchbox" in names and "Spotify" in names
        assert "Quiet Tool" not in names and "Daily Driver" not in names
        wb = names["Watchbox"]
        assert wb["usage"]["level"] == "unused" and wb["monthly_cost"] == 500 and wb["annual_cost"] == 6000 and wb["reasons"]
        cancel = next(o for o in wb["options"] if o["kind"] == "cancel")
        assert cancel["pricing"] == "your_data" and cancel["monthly_savings"] == 500
        sp = names["Spotify"]
        assert sp["usage"]["level"] == "low"
        est = next(o for o in sp["options"] if o["kind"] == "cheaper_plan" and o["pricing"] == "estimate")
        assert est["monthly_savings"] == 200 and "assumes" in est["note"].lower()
        generic = [o for o in sp["options"] if o["pricing"] == "generic"]
        assert generic and all(o["monthly_savings"] is None for o in generic)  # no invented prices
        # totals: verified only counts the unused subscription; the estimate is separate; nothing doubled
        assert alt["summary"]["verified_monthly"] == 500 and alt["summary"]["estimated_monthly"] == 200
        assert sum(i["counted_verified_monthly"] for i in alt["items"]) == 500
        assert sum(i["counted_estimated_monthly"] for i in alt["items"]) == 200
        dash = client.get("/api/v1/dashboard", headers=h).json()
        assert dash["potential_monthly_savings"] == 500  # same figure as Alternatives' verified total
        assert client.get("/api/v1/insights/savings", headers=h).json()["verified_monthly"] == 500

        # Goals feed insights: a goal + verified savings -> goal_impact insight, recomputed on create
        g = client.post("/api/v1/goals", json={"name": "Camera", "target_amount": "6000", "current_amount": "0",
                                               "target_date": iso(TODAY + timedelta(days=300))}, headers=h)
        assert g.status_code == 201
        gi = [i for i in client.get("/api/v1/insights", headers=h).json() if i["kind"] == "goal_impact"]
        assert gi and "Camera" in gi[0]["title"] and gi[0]["monthly_savings"] == 0

        # Using the unused subscription again removes its insight and the verified savings (auto-recompute)
        client.post("/api/v1/usage", json={"subscription_id": a, "used_on": iso(TODAY)}, headers=h)
        kinds = {(i["kind"], i["subscription_id"]) for i in client.get("/api/v1/insights", headers=h).json()}
        assert ("unused", a) not in kinds
        assert client.get("/api/v1/insights/savings", headers=h).json()["verified_monthly"] == 0
        assert not [i for i in client.get("/api/v1/insights", headers=h).json() if i["kind"] == "goal_impact"]

        # Deleting a usage record flips it back; pausing the subscription removes everything about it
        client.delete(f"/api/v1/usage/{r['id']}", headers=h)  # the 40-days-ago record; "today" use remains -> still used
        assert ("unused", a) not in {(i["kind"], i["subscription_id"]) for i in client.get("/api/v1/insights", headers=h).json()}
        client.patch(f"/api/v1/subscriptions/{c}", json={"status": "paused"}, headers=h)
        alt2 = client.get("/api/v1/alternatives", headers=h).json()
        # Spotify is paused so it vanishes; Watchbox now has exactly one recent use -> "low value" (estimate 500/2)
        assert {i["name"] for i in alt2["items"]} == {"Watchbox"} and alt2["items"][0]["usage"]["level"] == "low"
        assert alt2["summary"]["estimated_monthly"] == 250 and alt2["summary"]["verified_monthly"] == 0
        client.delete(f"/api/v1/subscriptions/{a}", headers=h)
        assert client.get("/api/v1/usage/stats", headers=h).json() is not None
    finally:
        client.post("/api/v1/settings/delete-account", json={"password": PASSWORD}, headers=h)


def test_overlap_not_double_counted_with_unused(client):
    h = _user(client, "overlap")
    try:
        a = _mk_sub(client, h, "StreamA", 500)
        _log(client, h, a, 45)  # unused
        b = _mk_sub(client, h, "StreamB", 300)
        for d in range(0, 6):
            _log(client, h, b, d)
        ins = client.get("/api/v1/insights", headers=h).json()
        assert any(i["kind"] == "overlap" for i in ins)
        assert client.get("/api/v1/insights/savings", headers=h).json()["verified_monthly"] == 500  # not 500 + overlap's 500
        assert client.get("/api/v1/dashboard", headers=h).json()["potential_monthly_savings"] == 500
    finally:
        client.post("/api/v1/settings/delete-account", json={"password": PASSWORD}, headers=h)
