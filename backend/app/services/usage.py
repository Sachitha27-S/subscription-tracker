"""Usage statistics and billing-period maths.

Terminology used throughout:
  usage day   - a calendar day on which the user used the service at least once
  uses        - total count of uses (a day can have several)
  minutes     - optional time spent, summed over records that include a duration
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from dateutil.relativedelta import relativedelta
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Subscription, UsageRecord
from app.services.subscriptions import effective_next_renewal, monthly_cost

# Categories where "how long did you use it" is meaningful. Everything else is tracked by days only.
TIME_CATEGORIES = {"Entertainment", "Music", "Gaming", "Education", "Health & Fitness"}

_CYCLE = {
    "weekly": relativedelta(weeks=1),
    "monthly": relativedelta(months=1),
    "quarterly": relativedelta(months=3),
    "yearly": relativedelta(years=1),
}


def usage_metric(sub: Subscription) -> str:
    """'time' when duration is a sensible measure for this kind of service, otherwise 'days'."""
    return "time" if sub.category in TIME_CATEGORIES else "days"


def billing_period(sub: Subscription, offset: int = 0, today: date | None = None) -> tuple[date, date, bool]:
    """(start, end_inclusive, anchored_on_renewal) for the billing period `offset` periods back (0 = current).

    Anchored on the subscription's renewal date when it has one; otherwise falls back to calendar months.
    """
    today = today or date.today()
    offset = min(0, offset)
    n = -offset
    renewal = effective_next_renewal(sub, today) if sub.status == "active" else None
    if renewal is None and sub.next_renewal and sub.status != "active":
        renewal = sub.next_renewal  # paused/cancelled: keep the last known anchor, rolled forward below
        step = _CYCLE[sub.billing_cycle]
        while renewal < today:
            renewal = renewal + step
    if renewal is not None:
        step = _CYCLE[sub.billing_cycle]
        end_excl = renewal - step * n
        start = end_excl - step
        return start, end_excl - timedelta(days=1), True
    first = today.replace(day=1) - relativedelta(months=n)
    return first, first + relativedelta(months=1) - timedelta(days=1), False


def _records(db: Session, user_id: int, sub_id: int, start: date, end: date) -> list[UsageRecord]:
    return list(
        db.scalars(
            select(UsageRecord)
            .where(
                UsageRecord.user_id == user_id,
                UsageRecord.subscription_id == sub_id,
                UsageRecord.used_on >= start,
                UsageRecord.used_on <= end,
            )
            .order_by(UsageRecord.used_on.desc(), UsageRecord.id.desc())
        )
    )


def _aggregate(records: list[UsageRecord]) -> dict:
    per_day: dict[date, dict] = defaultdict(lambda: {"uses": 0, "minutes": 0})
    for r in records:
        per_day[r.used_on]["uses"] += r.quantity
        per_day[r.used_on]["minutes"] += r.duration_minutes or 0
    return {
        "usage_days": len(per_day),
        "total_uses": sum(d["uses"] for d in per_day.values()),
        "total_minutes": sum(d["minutes"] for d in per_day.values()),
        "per_day": per_day,
    }


def period_summary(db: Session, user_id: int, sub: Subscription, offset: int = 0, today: date | None = None) -> dict:
    today = today or date.today()
    start, end, anchored = billing_period(sub, offset, today)
    recs = _records(db, user_id, sub.id, start, end)
    agg = _aggregate(recs)
    cost = Decimal(sub.amount)
    hours = Decimal(agg["total_minutes"]) / 60
    in_progress = start <= today <= end
    return {
        "subscription_id": sub.id,
        "name": sub.name,
        "category": sub.category,
        "metric": usage_metric(sub),
        "billing_cycle": sub.billing_cycle,
        "period_cost": cost,
        "period_start": start,
        "period_end": end,
        "anchored_on_renewal": anchored,
        "in_progress": in_progress,
        "offset": min(0, offset),
        "usage_days": agg["usage_days"],
        "total_uses": agg["total_uses"],
        "total_hours": hours.quantize(Decimal("0.1")),
        "cost_per_usage_day": (cost / agg["usage_days"]).quantize(Decimal("0.01")) if agg["usage_days"] else None,
        "cost_per_hour": (cost / hours).quantize(Decimal("0.01")) if hours > 0 else None,
        "days": [
            {"date": d, "uses": v["uses"], "minutes": v["minutes"]} for d, v in sorted(agg["per_day"].items())
        ],
        "records": recs,
    }


def usage_summaries(db: Session, user_id: int, subs: list[Subscription], today: date | None = None) -> dict[int, dict]:
    """Rolling 30-day view per subscription (used by insights, alternatives and stats).

    Three queries in total regardless of how many subscriptions there are.
    """
    today = today or date.today()
    d30, d60 = today - timedelta(days=29), today - timedelta(days=59)
    ids = [s.id for s in subs]
    if not ids:
        return {}
    recent = db.scalars(
        select(UsageRecord).where(UsageRecord.user_id == user_id, UsageRecord.subscription_id.in_(ids), UsageRecord.used_on >= d60)
    ).all()
    last_used = dict(
        db.execute(
            select(UsageRecord.subscription_id, func.max(UsageRecord.used_on))
            .where(UsageRecord.user_id == user_id, UsageRecord.subscription_id.in_(ids))
            .group_by(UsageRecord.subscription_id)
        ).all()
    )
    by_sub: dict[int, list[UsageRecord]] = defaultdict(list)
    for r in recent:
        by_sub[r.subscription_id].append(r)

    out: dict[int, dict] = {}
    for s in subs:
        recs = by_sub.get(s.id, [])
        cur = _aggregate([r for r in recs if r.used_on >= d30 and r.used_on <= today])
        prev = _aggregate([r for r in recs if d60 <= r.used_on < d30])
        cost = monthly_cost(s)
        uses, days = cur["total_uses"], cur["usage_days"]
        hours = Decimal(cur["total_minutes"]) / 60
        out[s.id] = {
            "tracked": s.id in last_used,
            "last_used": last_used.get(s.id),
            "metric": usage_metric(s),
            "uses_last_30_days": uses,
            "usage_days_last_30": days,
            "hours_last_30_days": hours.quantize(Decimal("0.1")),
            "uses_previous_30_days": prev["total_uses"],
            "monthly_cost": cost,
            "cost_per_use": (cost / uses).quantize(Decimal("0.01")) if uses else None,
            "cost_per_usage_day": (cost / days).quantize(Decimal("0.01")) if days else None,
            "cost_per_hour": (cost / hours).quantize(Decimal("0.01")) if hours > 0 else None,
            "trend": "up" if uses > prev["total_uses"] else "down" if uses < prev["total_uses"] else "flat",
        }
    return out


def usage_summary(db: Session, user_id: int, sub: Subscription, today: date | None = None) -> dict:
    return usage_summaries(db, user_id, [sub], today)[sub.id]