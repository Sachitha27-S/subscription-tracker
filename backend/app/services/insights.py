"""Insight generation.

Methods used (stated honestly on every insight via the `method` field):
  rule              - transparent threshold rules on the user's own data
  isolation_forest  - scikit-learn IsolationForest, UNSUPERVISED anomaly detection
                      on the user's transaction amounts (needs >= 40 transactions)
  linear_regression - scikit-learn LinearRegression over monthly subscription
                      spend (needs >= 4 months of history)

No model is pre-trained; the unsupervised models are fitted on the user's own
data at request time, and are skipped when there isn't enough data.
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Insight, Subscription, Transaction, UserPreference
from app.services.merchants import ALTERNATIVES
from app.services.subscriptions import monthly_cost
from app.services.usage import usage_summary

OVERLAP_CATEGORIES = {"Entertainment", "Music", "Cloud & Software", "News & Reading", "Gaming"}


def _q(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"))


def _fmt(x) -> str:
    return f"{Decimal(x):,.2f}"


def build_insights(db: Session, user_id: int, today: date | None = None) -> list[dict]:
    today = today or date.today()
    subs = db.scalars(
        select(Subscription).where(Subscription.user_id == user_id, Subscription.status == "active")
    ).all()
    out: list[dict] = []

    # 1) Usage-based waste (only when the user actually tracks usage - never guessed).
    for s in subs:
        u = usage_summary(db, user_id, s, today)
        cost = monthly_cost(s)
        old_enough = s.start_date is None or (today - s.start_date).days >= 30
        if not u["tracked"] or not old_enough:
            continue
        if u["uses_last_30_days"] == 0:
            out.append(dict(
                subscription_id=s.id, kind="unused", recommendation="cancel",
                title=f"{s.name} hasn't been used in 30 days",
                explanation=(f"You logged usage for {s.name} before, but none in the last 30 days, while it costs "
                             f"{_fmt(cost)}/month. Pausing or cancelling would save about {_fmt(cost * 12)} a year."),
                monthly_savings=cost, confidence=_q(0.8), method="rule", dedupe_key=f"unused:{s.id}",
                data={"uses_30d": 0, "monthly_cost": float(cost)},
            ))
        elif u["uses_last_30_days"] <= 2:
            out.append(dict(
                subscription_id=s.id, kind="low_value", recommendation="downgrade",
                title=f"{s.name} is barely used ({u['uses_last_30_days']}x in 30 days)",
                explanation=(f"That is {_fmt(u['cost_per_use'])} per use. A cheaper plan, or pausing until you need it, "
                             f"could save up to {_fmt(cost / 2)}/month (assuming a plan at roughly half the price)."),
                monthly_savings=_q(cost / 2), confidence=_q(0.6), method="rule", dedupe_key=f"low_value:{s.id}",
                data={"uses_30d": u["uses_last_30_days"], "cost_per_use": float(u["cost_per_use"])},
            ))

    # 2) Price increases (from the user's own charge history).
    for s in subs:
        if s.previous_amount and Decimal(s.amount) > Decimal(s.previous_amount):
            diff_m = monthly_cost(s) - (Decimal(s.previous_amount) * (monthly_cost(s) / Decimal(s.amount)))
            pct = (Decimal(s.amount) / Decimal(s.previous_amount) - 1) * 100
            out.append(dict(
                subscription_id=s.id, kind="price_increase", recommendation="review",
                title=f"{s.name} went up {pct:.0f}%",
                explanation=(f"Your charge rose from {_fmt(s.previous_amount)} to {_fmt(s.amount)} "
                             f"({_fmt(diff_m * 12)} more per year). Check whether a cheaper plan or annual billing is available."),
                monthly_savings=_q(0), confidence=_q(0.9), method="rule", dedupe_key=f"price:{s.id}:{s.amount}",
                data={"previous": float(s.previous_amount), "current": float(s.amount)},
            ))

    # 3) Overlapping services in the same category.
    by_cat: dict[str, list[Subscription]] = defaultdict(list)
    for s in subs:
        if s.category in OVERLAP_CATEGORIES:
            by_cat[s.category].append(s)
    for cat, group in by_cat.items():
        if len(group) >= 3 or (cat in ("Entertainment", "Music") and len(group) >= 2):
            cheapest = min(group, key=monthly_cost)
            names = ", ".join(g.name for g in group)
            out.append(dict(
                subscription_id=None, kind="overlap", recommendation="review",
                title=f"{len(group)} overlapping {cat.lower()} subscriptions",
                explanation=(f"You pay for {names}. Many people rotate between services instead of paying for all at once. "
                             f"Dropping the least-used one (e.g. {cheapest.name}) would save at least {_fmt(monthly_cost(cheapest))}/month."),
                monthly_savings=monthly_cost(cheapest), confidence=_q(0.45), method="rule", dedupe_key=f"overlap:{cat}",
                data={"subscriptions": [g.name for g in group]},
            ))

    # 4) Cheaper-plan suggestions for well-known services (generic guidance, low confidence).
    flagged = {i["subscription_id"] for i in out if i["subscription_id"]}
    for s in subs:
        alt = ALTERNATIVES.get(s.name)
        if alt and s.id not in flagged:
            out.append(dict(
                subscription_id=s.id, kind="cheaper_alternative", recommendation="downgrade",
                title=f"A cheaper way to keep {s.name}",
                explanation=f"{alt} This is general guidance, not a quote - plan prices vary, so check the current options.",
                monthly_savings=_q(0), confidence=_q(0.3), method="rule", dedupe_key=f"alt:{s.id}",
                data={},
            ))

    # 5) ML: transaction anomalies + spending trend.
    txns = db.scalars(select(Transaction).where(Transaction.user_id == user_id, Transaction.is_refund.is_(False))).all()
    out += _anomalies(txns, today)
    out += _trend(db, user_id, txns, today)

    # 6) Budget check
    prefs = db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
    if prefs and prefs.monthly_budget:
        total = sum((monthly_cost(s) for s in subs), Decimal(0))
        if total > Decimal(prefs.monthly_budget):
            out.append(dict(
                subscription_id=None, kind="over_budget", recommendation="review",
                title="Subscriptions exceed your monthly budget",
                explanation=f"You spend {_fmt(total)}/month on subscriptions against a budget of {_fmt(prefs.monthly_budget)}.",
                monthly_savings=_q(total - Decimal(prefs.monthly_budget)), confidence=_q(0.95), method="rule",
                dedupe_key="over_budget", data={"total": float(total)},
            ))
    return out


def _anomalies(txns: list[Transaction], today: date) -> list[dict]:
    if len(txns) < 40:
        return []
    df = pd.DataFrame({"id": [t.id for t in txns], "m": [t.merchant for t in txns],
                       "d": [t.txn_date for t in txns], "a": [float(t.amount) for t in txns]})
    df["la"] = np.log1p(df["a"])
    counts = df.groupby("m")["a"].transform("count")
    med = df.groupby("m")["la"].transform("median")
    X = np.c_[df["la"], df["la"] - med, np.log1p(counts)]
    model = IsolationForest(n_estimators=200, contamination=0.03, random_state=42).fit(X)
    df["flag"] = model.predict(X) == -1
    cutoff = today - timedelta(days=60)
    res = []
    for r in df[df["flag"]].itertuples():
        # Only surface unusually HIGH charges that are recent and well above the merchant's norm.
        if r.d < cutoff:
            continue
        typical = float(np.expm1(df.loc[df["m"] == r.m, "la"].median()))
        if r.a < typical * 1.8:
            continue
        res.append(dict(
            subscription_id=None, kind="anomaly", recommendation="review",
            title=f"Unusual charge at {r.m}",
            explanation=(f"A charge of {r.a:,.2f} on {r.d.isoformat()} is much higher than your typical "
                         f"{typical:,.2f} there. Flagged by an unsupervised Isolation Forest fitted on your own transactions."),
            monthly_savings=_q(0), confidence=_q(0.55), method="isolation_forest", dedupe_key=f"anomaly:{r.id}",
            data={"transaction_id": int(r.id), "amount": r.a, "typical": round(typical, 2)},
        ))
    return res[:5]


def _trend(db: Session, user_id: int, txns: list[Transaction], today: date) -> list[dict]:
    sub_txns = [t for t in txns if t.subscription_id]
    if not sub_txns:
        return []
    df = pd.DataFrame({"d": pd.to_datetime([t.txn_date for t in sub_txns]), "a": [float(t.amount) for t in sub_txns]})
    monthly = df.groupby(df["d"].dt.to_period("M"))["a"].sum()
    # Drop the current (partial) month.
    monthly = monthly[monthly.index < pd.Period(today, "M")]
    if len(monthly) < 4:
        return []
    monthly = monthly.tail(12)
    X = np.arange(len(monthly)).reshape(-1, 1)
    y = monthly.to_numpy()
    lr = LinearRegression().fit(X, y)
    slope, r2 = float(lr.coef_[0]), float(lr.score(X, y))
    rel = slope / float(y.mean()) if y.mean() else 0
    if abs(rel) < 0.03 or r2 < 0.4:
        return []
    up = slope > 0
    return [dict(
        subscription_id=None, kind="trend", recommendation="review" if up else "keep",
        title="Subscription spending is " + ("rising" if up else "falling"),
        explanation=(f"Over the last {len(monthly)} months your subscription spending is trending "
                     f"{'up' if up else 'down'} by about {abs(slope):,.2f} per month (linear fit, R²={r2:.2f})."),
        monthly_savings=_q(0), confidence=_q(min(0.9, r2)), method="linear_regression", dedupe_key="trend",
        data={"slope": round(slope, 2), "r2": round(r2, 2), "months": len(monthly)},
    )]


def refresh_insights(db: Session, user_id: int) -> list[Insight]:
    """Regenerate active insights, preserving anything the user dismissed."""
    dismissed = set(
        db.scalars(select(Insight.dedupe_key).where(Insight.user_id == user_id, Insight.status == "dismissed")).all()
    )
    db.execute(delete(Insight).where(Insight.user_id == user_id, Insight.status == "active"))
    for item in build_insights(db, user_id):
        if item["dedupe_key"] in dismissed:
            continue
        db.add(Insight(user_id=user_id, **item))
    db.commit()
    return list(
        db.scalars(
            select(Insight).where(Insight.user_id == user_id, Insight.status == "active").order_by(
                Insight.monthly_savings.desc(), Insight.confidence.desc()
            )
        )
    )


def potential_monthly_savings(insights: list[Insight]) -> Decimal:
    """Sum of the best evidence-backed saving per subscription (confidence >= 0.5)."""
    best: dict[int | str, Decimal] = {}
    for i in insights:
        if i.status != "active" or Decimal(i.confidence) < Decimal("0.5") or i.kind in ("over_budget", "anomaly", "trend"):
            continue
        key = i.subscription_id if i.subscription_id else f"g:{i.dedupe_key}"
        best[key] = max(best.get(key, Decimal(0)), Decimal(i.monthly_savings))
    return sum(best.values(), Decimal(0))
