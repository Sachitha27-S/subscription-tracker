"""Insight generation - every insight is computed from the signed-in user's own data.

Methods (stated on every insight via `method`):
  rule              - transparent threshold rules over the user's data
  isolation_forest  - scikit-learn IsolationForest, UNSUPERVISED anomaly detection on the
                      user's transaction amounts (needs >= 40 transactions)
  linear_regression - scikit-learn LinearRegression over monthly subscription spend
                      (needs >= 4 full months)

Each insight carries, in `data`:
  supporting      - list of {label, value} facts behind the conclusion
  action          - the concrete next step
  savings_basis   - "your_data" (arithmetic on the user's own charges), "estimate" (an
                    assumption, labelled as such) or "none"

No model is pre-trained and nothing is concluded when the data is missing; see `readiness`.
"""
import logging
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import Insight, SavingsGoal, Subscription, Transaction, UsageRecord, UserPreference
from app.services.goals import goal_view
from app.services.subscriptions import effective_next_renewal, monthly_cost
from app.services.usage import usage_summaries

log = logging.getLogger(__name__)

OVERLAP_CATEGORIES = {"Entertainment", "Music", "Cloud & Software", "News & Reading", "Gaming"}
MIN_TXNS_ANOMALY = 40
MIN_MONTHS_TREND = 4
# Insight kinds that never contribute to a savings total.
NON_SAVING_KINDS = {"over_budget", "anomaly", "trend", "goal_impact", "price_increase", "concentration"}


def _q(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"))


def _fmt(x) -> str:
    return f"{Decimal(x):,.2f}"


def _data(supporting: list[tuple[str, str]], action: str, basis: str = "none", **extra) -> dict:
    return {"supporting": [{"label": a, "value": b} for a, b in supporting], "action": action, "savings_basis": basis, **extra}


def build_insights(db: Session, user_id: int, today: date | None = None) -> list[dict]:
    today = today or date.today()
    subs = db.scalars(select(Subscription).where(Subscription.user_id == user_id, Subscription.status == "active")).all()
    out: list[dict] = []
    total_monthly = sum((monthly_cost(s) for s in subs), Decimal(0))
    usage = usage_summaries(db, user_id, subs, today)

    # 1) Usage-based waste. Only for subscriptions where the user actually logs usage: we never guess.
    for s in subs:
        u, cost = usage[s.id], monthly_cost(s)
        old_enough = s.start_date is None or (today - s.start_date).days >= 30
        if not u["tracked"] or not old_enough:
            continue
        last_used = u['last_used']
        renewal = effective_next_renewal(s, today)
        when = f" before it renews on {renewal.strftime('%d %b')}" if renewal else ""
        if u["uses_last_30_days"] == 0:
            out.append(dict(
                subscription_id=s.id, kind="unused", recommendation="cancel",
                title=f"{s.name} hasn't been used in 30 days",
                explanation=(f"You've logged usage for {s.name} before, but nothing in the last 30 days, while it costs "
                             f"{_fmt(cost)}/month. Pausing or cancelling would free about {_fmt(cost * 12)} a year."),
                monthly_savings=cost, confidence=_q(0.8), method="rule", dedupe_key=f"unused:{s.id}",
                data=_data(
                    [("Uses in last 30 days", "0"), ("Last logged use", last_used.strftime("%d %b %Y") if last_used else "never"),
                     ("Monthly cost", _fmt(cost)), ("Yearly cost", _fmt(cost * 12))],
                    f"Cancel or pause {s.name}{when}.", "your_data", subscription_ids=[s.id]),
            ))
        elif u["uses_last_30_days"] <= 2:
            sup = [("Uses in last 30 days", str(u["uses_last_30_days"])), ("Monthly cost", _fmt(cost)), ("Cost per use", _fmt(u["cost_per_use"]))]
            if u["cost_per_hour"]:
                sup.append(("Cost per hour", _fmt(u["cost_per_hour"])))
            out.append(dict(
                subscription_id=s.id, kind="low_value", recommendation="downgrade",
                title=f"{s.name} is barely used ({u['uses_last_30_days']}x in 30 days)",
                explanation=(f"That works out at {_fmt(u['cost_per_use'])} per use. A cheaper plan, or pausing until you need it, "
                             f"could save money. The figure shown assumes a plan about half the price - an estimate, not a quote."),
                monthly_savings=_q(cost / 2), confidence=_q(0.6), method="rule", dedupe_key=f"low_value:{s.id}",
                data=_data(sup, f"Compare cheaper plans for {s.name}, or pause it{when}.", "estimate", subscription_ids=[s.id]),
            ))

    # 2) Price increases (from the user's own charge history).
    for s in subs:
        if s.previous_amount and Decimal(s.amount) > Decimal(s.previous_amount):
            pct = (Decimal(s.amount) / Decimal(s.previous_amount) - 1) * 100
            extra_year = (Decimal(s.amount) - Decimal(s.previous_amount)) * {"weekly": 52, "monthly": 12, "quarterly": 4, "yearly": 1}[s.billing_cycle]
            out.append(dict(
                subscription_id=s.id, kind="price_increase", recommendation="review",
                title=f"{s.name} went up {pct:.0f}%",
                explanation=f"Your charge rose from {_fmt(s.previous_amount)} to {_fmt(s.amount)}, which is {_fmt(extra_year)} more per year.",
                monthly_savings=_q(0), confidence=_q(0.9), method="rule", dedupe_key=f"price:{s.id}:{s.amount}",
                data=_data([("Previous charge", _fmt(s.previous_amount)), ("Current charge", _fmt(s.amount)),
                            ("Increase", f"{pct:.0f}%"), ("Extra per year", _fmt(extra_year))],
                           f"Check whether {s.name} has a cheaper plan or discounted annual billing, or whether it's still worth it.",
                           previous=float(s.previous_amount), current=float(s.amount)),
            ))

    # 3) Overlapping services in the same category.
    by_cat: dict[str, list[Subscription]] = defaultdict(list)
    for s in subs:
        if s.category in OVERLAP_CATEGORIES:
            by_cat[s.category].append(s)
    for cat, group in by_cat.items():
        if len(group) >= 3 or (cat in ("Entertainment", "Music") and len(group) >= 2):
            # Suggest dropping the least-used one if usage is tracked, otherwise the cheapest.
            tracked = [g for g in group if usage[g.id]["tracked"]]
            pick = min(tracked, key=lambda g: usage[g.id]["uses_last_30_days"]) if len(tracked) == len(group) else min(group, key=monthly_cost)
            why = "least-used" if len(tracked) == len(group) else "cheapest"
            out.append(dict(
                subscription_id=None, kind="overlap", recommendation="review",
                title=f"{len(group)} overlapping {cat.lower()} subscriptions",
                explanation=(f"You pay for {', '.join(g.name for g in group)}. Many people rotate between services rather than paying for all at once. "
                             f"Dropping the {why} one ({pick.name}) would free {_fmt(monthly_cost(pick))}/month."),
                monthly_savings=monthly_cost(pick), confidence=_q(0.45), method="rule", dedupe_key=f"overlap:{cat}",
                data=_data([(g.name, f"{_fmt(monthly_cost(g))}/mo") for g in group],
                           f"Decide which of these you could do without; {pick.name} is the {why}.", "your_data",
                           subscription_ids=[g.id for g in group], suggested_drop=pick.id),
            ))

    # 4) One subscription dominating the budget.
    if len(subs) >= 3 and total_monthly > 0:
        top = max(subs, key=monthly_cost)
        share = monthly_cost(top) / total_monthly
        if share >= Decimal("0.4"):
            out.append(dict(
                subscription_id=top.id, kind="concentration", recommendation="review",
                title=f"{top.name} is {share:.0%} of your subscription spend",
                explanation=f"{top.name} costs {_fmt(monthly_cost(top))}/month out of {_fmt(total_monthly)} in total, so it deserves a regular check that it's worth it.",
                monthly_savings=_q(0), confidence=_q(0.7), method="rule", dedupe_key=f"concentration:{top.id}",
                data=_data([(top.name, f"{_fmt(monthly_cost(top))}/mo"), ("All subscriptions", f"{_fmt(total_monthly)}/mo"), ("Share", f"{share:.0%}")],
                           f"Log your usage of {top.name} to see whether it earns its cost."),
            ))

    # 5) ML: transaction anomalies + spending trend.
    txns = db.scalars(select(Transaction).where(Transaction.user_id == user_id, Transaction.is_refund.is_(False))).all()
    out += _anomalies(txns, today)
    out += _trend(txns, today)

    # 6) Budget check.
    prefs = db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
    if prefs and prefs.monthly_budget and total_monthly > Decimal(prefs.monthly_budget):
        over = total_monthly - Decimal(prefs.monthly_budget)
        out.append(dict(
            subscription_id=None, kind="over_budget", recommendation="review",
            title="Subscriptions exceed your monthly budget",
            explanation=f"You spend {_fmt(total_monthly)}/month on subscriptions against a budget of {_fmt(prefs.monthly_budget)}.",
            monthly_savings=_q(over), confidence=_q(0.95), method="rule", dedupe_key="over_budget",
            data=_data([("Monthly spend", _fmt(total_monthly)), ("Budget", _fmt(prefs.monthly_budget)), ("Over by", _fmt(over))],
                       f"Reduce spending by {_fmt(over)}/month to get back within budget."),
        ))

    # 7) Goal impact: only when there is a verified saving AND an unfinished goal.
    verified = _verified_from_dicts(out)
    if verified > 0:
        goals = db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user_id).order_by(SavingsGoal.created_at)).all()
        for g in goals:
            v = goal_view(g, verified, today)
            if v["is_complete"]:
                continue
            if v["months_sooner"]:
                msg = f"Putting {_fmt(verified)}/month of verified subscription savings toward \"{g.name}\" could reach it {v['months_sooner']} month(s) sooner."
            elif v["months_to_goal_with_subscription_savings_only"]:
                msg = f"Those savings alone ({_fmt(verified)}/month) would fund \"{g.name}\" in about {v['months_to_goal_with_subscription_savings_only']} months."
            else:
                continue
            sup = [("Verified savings", f"{_fmt(verified)}/mo"), ("Left to save", _fmt(v["remaining_amount"]))]
            if v["suggested_monthly_saving"]:
                sup.append(("Suggested monthly saving", _fmt(v["suggested_monthly_saving"])))
            out.append(dict(
                subscription_id=None, kind="goal_impact", recommendation="keep",
                title=f"Subscription savings could speed up \"{g.name}\"", explanation=msg,
                monthly_savings=_q(0), confidence=_q(0.7), method="rule", dedupe_key=f"goal:{g.id}",
                data=_data(sup, f"Redirect the freed money to \"{g.name}\" once you act on the savings above.", goal_id=g.id),
            ))
    return out


def _verified_from_dicts(items: list[dict]) -> Decimal:
    class _I:  # adapt dicts to the Insight-shaped helper
        def __init__(self, d):
            self.status, self.kind, self.subscription_id = "active", d["kind"], d["subscription_id"]
            self.monthly_savings, self.confidence, self.data, self.dedupe_key = d["monthly_savings"], d["confidence"], d["data"], d["dedupe_key"]

    return Decimal(str(savings_breakdown([_I(d) for d in items])["verified_monthly"]))


def _anomalies(txns: list[Transaction], today: date) -> list[dict]:
    if len(txns) < MIN_TXNS_ANOMALY:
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
        if r.d < cutoff:
            continue
        typical = float(np.expm1(df.loc[df["m"] == r.m, "la"].median()))
        if r.a < typical * 1.8:  # only unusually HIGH charges
            continue
        res.append(dict(
            subscription_id=None, kind="anomaly", recommendation="review",
            title=f"Unusual charge at {r.m}",
            explanation=(f"A charge of {r.a:,.2f} on {r.d.isoformat()} is much higher than your typical {typical:,.2f} there. "
                         f"Flagged by an unsupervised Isolation Forest fitted on your own transactions."),
            monthly_savings=_q(0), confidence=_q(0.55), method="isolation_forest", dedupe_key=f"anomaly:{r.id}",
            data=_data([("Charge", f"{r.a:,.2f}"), ("Date", r.d.isoformat()), ("Typical at this merchant", f"{typical:,.2f}")],
                       "Check this charge against your records; dispute it if it's wrong.", transaction_id=int(r.id)),
        ))
    return res[:5]


def _trend(txns: list[Transaction], today: date) -> list[dict]:
    sub_txns = [t for t in txns if t.subscription_id]
    if not sub_txns:
        return []
    df = pd.DataFrame({"d": pd.to_datetime([t.txn_date for t in sub_txns]), "a": [float(t.amount) for t in sub_txns]})
    monthly = df.groupby(df["d"].dt.to_period("M"))["a"].sum()
    monthly = monthly[monthly.index < pd.Period(today, "M")]  # drop the partial current month
    if len(monthly) < MIN_MONTHS_TREND:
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
        explanation=f"Over the last {len(monthly)} full months your subscription spending is trending {'up' if up else 'down'} by about {abs(slope):,.2f} per month.",
        monthly_savings=_q(0), confidence=_q(min(0.9, r2)), method="linear_regression", dedupe_key="trend",
        data=_data([("Trend per month", f"{slope:+,.2f}"), ("Fit quality (R²)", f"{r2:.2f}"), ("Months analysed", str(len(monthly)))],
                   "Review which subscriptions were added or raised their price in this period.", slope=round(slope, 2), r2=round(r2, 2)),
    )]


def refresh_insights(db: Session, user_id: int) -> list[Insight]:
    """Regenerate active insights, preserving anything the user dismissed."""
    dismissed = set(db.scalars(select(Insight.dedupe_key).where(Insight.user_id == user_id, Insight.status == "dismissed")).all())
    new = build_insights(db, user_id)  # build first: a failure here leaves the old insights intact
    db.execute(delete(Insight).where(Insight.user_id == user_id, Insight.status == "active"))
    for item in new:
        if item["dedupe_key"] not in dismissed:
            db.add(Insight(user_id=user_id, **item))
    db.commit()
    return list(db.scalars(select(Insight).where(Insight.user_id == user_id, Insight.status == "active")
                           .order_by(Insight.monthly_savings.desc(), Insight.confidence.desc())))


def recompute_insights(db: Session, user_id: int) -> None:
    """Called after any change that can alter insights (import, subscription/usage/goal edits).
    Never lets an analysis failure break the user's actual action."""
    try:
        prefs = db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
        if prefs is None or prefs.insights_enabled:
            refresh_insights(db, user_id)
    except Exception:  # noqa: BLE001
        db.rollback()
        log.exception("insight recompute failed for user %s", user_id)


def savings_breakdown(insights) -> dict:
    """Savings split by how trustworthy the number is, never counting one subscription twice.

    verified  - arithmetic on the user's own charges (e.g. cancelling an unused subscription), confidence >= 0.5
    estimated - assumption-based (e.g. 'a plan half the price'); only for subscriptions with no verified saving
    """
    def ids_of(i) -> list[int]:
        d = i.data or {}
        return list(d.get("subscription_ids") or ([i.subscription_id] if i.subscription_id else []))

    usable = [i for i in insights if i.status == "active" and i.kind not in NON_SAVING_KINDS and Decimal(i.monthly_savings) > 0]
    verified_by_sub: dict[int, Decimal] = {}
    groups: list = []
    for i in usable:
        basis = (i.data or {}).get("savings_basis")
        if basis != "your_data" or Decimal(i.confidence) < Decimal("0.5"):
            continue
        ids = ids_of(i)
        if len(ids) == 1:
            verified_by_sub[ids[0]] = max(verified_by_sub.get(ids[0], Decimal(0)), Decimal(i.monthly_savings))
        else:
            groups.append((i, ids))
    verified = sum(verified_by_sub.values(), Decimal(0))
    for i, ids in groups:  # group savings only count if none of its members is already counted
        if not any(x in verified_by_sub for x in ids):
            verified += Decimal(i.monthly_savings)
    counted = set(verified_by_sub)
    est_by_sub: dict[int, Decimal] = {}
    for i in usable:
        ids = ids_of(i)
        if (i.data or {}).get("savings_basis") == "estimate" and len(ids) == 1 and ids[0] not in counted:
            est_by_sub[ids[0]] = max(est_by_sub.get(ids[0], Decimal(0)), Decimal(i.monthly_savings))
    estimated = sum(est_by_sub.values(), Decimal(0))
    return {"verified_monthly": verified, "estimated_monthly": estimated}


def potential_monthly_savings(insights) -> Decimal:
    """Headline number used by the dashboard and goals: verified savings only."""
    return savings_breakdown(insights)["verified_monthly"]


def readiness(db: Session, user_id: int, today: date | None = None) -> dict:
    """What data the analyses still need - lets the UI say 'not enough data' instead of staying silent."""
    today = today or date.today()
    n_txn = db.scalar(select(func.count(Transaction.id)).where(Transaction.user_id == user_id)) or 0
    subs = db.scalars(select(Subscription).where(Subscription.user_id == user_id, Subscription.status == "active")).all()
    tracked = db.scalar(select(func.count(func.distinct(UsageRecord.subscription_id))).where(UsageRecord.user_id == user_id)) or 0
    goals = db.scalar(select(func.count(SavingsGoal.id)).where(SavingsGoal.user_id == user_id)) or 0
    linked_months = {t for t in db.scalars(
        select(func.to_char(Transaction.txn_date, "YYYY-MM")).where(Transaction.user_id == user_id, Transaction.subscription_id.is_not(None)).distinct()
    )}
    full_months = len([m for m in linked_months if m < today.strftime("%Y-%m")])
    checks = [
        dict(key="usage", label="Waste detection (unused / low-value)", ready=tracked > 0,
             detail=f"{tracked} of {len(subs)} active subscriptions have usage logged." if tracked else
             "Log when you use a subscription on the Usage page. Without it Worthly can't tell whether you use it, so it won't guess."),
        dict(key="detection", label="Recurring payment detection", ready=n_txn >= 10,
             detail=f"{n_txn} transactions imported." if n_txn >= 10 else f"Import a bank statement CSV (you have {n_txn} transactions; a few months of history works best)."),
        dict(key="anomaly", label="Unusual-charge detection (Isolation Forest)", ready=n_txn >= MIN_TXNS_ANOMALY,
             detail=f"{n_txn} of {MIN_TXNS_ANOMALY} transactions needed." if n_txn < MIN_TXNS_ANOMALY else f"{n_txn} transactions available."),
        dict(key="trend", label="Spending trend (linear regression)", ready=full_months >= MIN_MONTHS_TREND,
             detail=f"{full_months} of {MIN_MONTHS_TREND} full months of subscription charges needed." if full_months < MIN_MONTHS_TREND else f"{full_months} months available."),
        dict(key="goals", label="Savings-goal impact", ready=goals > 0,
             detail=f"{goals} goal(s)." if goals else "Create a savings goal to see how savings could speed it up."),
    ]
    return {"transactions": n_txn, "active_subscriptions": len(subs), "subscriptions_with_usage": tracked, "goals": goals, "checks": checks}
