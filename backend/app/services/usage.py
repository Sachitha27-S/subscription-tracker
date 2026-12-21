from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Subscription, UsageRecord
from app.services.subscriptions import monthly_cost


def usage_summary(db: Session, user_id: int, sub: Subscription, today: date | None = None) -> dict:
    today = today or date.today()
    d30, d60 = today - timedelta(days=30), today - timedelta(days=60)

    def total(start: date, end: date) -> int:
        return int(
            db.scalar(
                select(func.coalesce(func.sum(UsageRecord.quantity), 0)).where(
                    UsageRecord.user_id == user_id,
                    UsageRecord.subscription_id == sub.id,
                    UsageRecord.used_on > start,
                    UsageRecord.used_on <= end,
                )
            )
            or 0
        )

    ever = db.scalar(
        select(func.count(UsageRecord.id)).where(UsageRecord.user_id == user_id, UsageRecord.subscription_id == sub.id)
    )
    last30, prev30 = total(d30, today), total(d60, d30)
    cost = monthly_cost(sub)
    cpu = (cost / last30).quantize(Decimal("0.01")) if last30 else None
    return {
        "tracked": bool(ever),
        "uses_last_30_days": last30,
        "uses_previous_30_days": prev30,
        "monthly_cost": cost,
        "cost_per_use": cpu,
        "trend": "up" if last30 > prev30 else "down" if last30 < prev30 else "flat",
    }
