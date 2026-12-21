from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Insight, Subscription, Transaction, UserPreference
from app.services.insights import potential_monthly_savings
from app.services.subscriptions import annual_cost, effective_next_renewal, monthly_cost


def build_dashboard(db: Session, user_id: int, today: date | None = None) -> dict:
    today = today or date.today()
    subs = db.scalars(select(Subscription).where(Subscription.user_id == user_id)).all()
    active = [s for s in subs if s.status == "active"]
    prefs = db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
    reminder_days = prefs.renewal_reminder_days if prefs else 7

    monthly = sum((monthly_cost(s) for s in active), Decimal(0))
    annual = sum((annual_cost(s) for s in active), Decimal(0))

    upcoming = []
    for s in active:
        nr = effective_next_renewal(s, today)
        if nr and (nr - today).days <= 30:
            upcoming.append({"subscription_id": s.id, "name": s.name, "category": s.category, "amount": s.amount,
                             "billing_cycle": s.billing_cycle, "renewal_date": nr, "days_until": (nr - today).days})
    upcoming.sort(key=lambda r: r["renewal_date"])

    cats: dict[str, Decimal] = defaultdict(Decimal)
    for s in active:
        cats[s.category] += monthly_cost(s)
    breakdown = [
        {"category": c, "monthly_amount": a, "percent": float(a / monthly * 100) if monthly else 0.0}
        for c, a in sorted(cats.items(), key=lambda kv: -kv[1])
    ]

    # Spending trend: charges linked to subscriptions, by calendar month, last 12 months.
    start = (today.replace(day=1) - timedelta(days=330)).replace(day=1)
    txns = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id, Transaction.subscription_id.is_not(None), Transaction.txn_date >= start
        )
    ).all()
    by_month: dict[str, Decimal] = defaultdict(Decimal)
    for t in txns:
        by_month[t.txn_date.strftime("%Y-%m")] += Decimal(t.amount)
    trend = [{"month": m, "amount": by_month[m]} for m in sorted(by_month)]

    detected = sorted([s for s in subs if s.source == "detected"], key=lambda s: s.created_at, reverse=True)[:5]
    insights = db.scalars(
        select(Insight).where(Insight.user_id == user_id, Insight.status == "active").order_by(
            Insight.monthly_savings.desc(), Insight.confidence.desc()
        )
    ).all()
    savings = potential_monthly_savings(list(insights))
    needs_review = sum(1 for s in subs if s.source == "detected" and not s.is_confirmed)

    return {
        "monthly_spend": monthly,
        "annual_spend": annual,
        "active_count": len(active),
        "paused_count": sum(1 for s in subs if s.status == "paused"),
        "cancelled_count": sum(1 for s in subs if s.status == "cancelled"),
        "upcoming_renewals": upcoming[:8],
        "renewals_within_reminder_window": sum(1 for r in upcoming if r["days_until"] <= reminder_days),
        "spending_trend": trend,
        "category_breakdown": breakdown,
        "recently_detected": detected,
        "insights": list(insights[:5]),
        "potential_monthly_savings": savings,
        "potential_annual_savings": savings * 12,
        "detected_needing_review": needs_review,
        "has_data": bool(subs),
    }
