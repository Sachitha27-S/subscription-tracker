"""Subscription maths and persistence of detected subscriptions."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Subscription, Transaction
from app.services.recurring import CYCLE_DAYS, detect_recurring

_TO_MONTHLY = {
    "weekly": Decimal(52) / Decimal(12),
    "monthly": Decimal(1),
    "quarterly": Decimal(1) / Decimal(3),
    "yearly": Decimal(1) / Decimal(12),
}


def monthly_cost(sub: Subscription) -> Decimal:
    return (Decimal(sub.amount) * _TO_MONTHLY[sub.billing_cycle]).quantize(Decimal("0.01"))


def annual_cost(sub: Subscription) -> Decimal:
    return (monthly_cost(sub) * 12).quantize(Decimal("0.01"))


def effective_next_renewal(sub: Subscription, today: date | None = None) -> date | None:
    """Roll a stored renewal date forward by whole billing cycles until it is in the future."""
    today = today or date.today()
    if sub.status != "active" or not sub.next_renewal:
        return sub.next_renewal if sub.status == "active" else None
    d = sub.next_renewal
    if d >= today:
        return d
    step = timedelta(days=round(CYCLE_DAYS[sub.billing_cycle]))
    skipped = (today - d).days // step.days + 1
    return d + step * skipped


def run_detection(db: Session, user_id: int) -> dict:
    """Detect recurring charges from the user's transactions and upsert subscriptions."""
    txns = db.scalars(select(Transaction).where(Transaction.user_id == user_id)).all()
    rows = [
        {"id": t.id, "merchant": t.merchant, "txn_date": t.txn_date, "amount": t.amount, "is_refund": t.is_refund}
        for t in txns
    ]
    candidates = detect_recurring(rows)
    created = updated = 0
    for c in candidates:
        sub = db.scalar(
            select(Subscription).where(Subscription.user_id == user_id, Subscription.merchant_key == c.merchant)
        )
        reason = " ".join(c.reasons)
        if sub is None:
            # A manually-added subscription with the same name is linked rather than duplicated.
            sub = db.scalar(
                select(Subscription).where(
                    Subscription.user_id == user_id,
                    Subscription.merchant_key.is_(None),
                    Subscription.name.ilike(c.merchant),
                )
            )
            if sub is not None:
                sub.merchant_key = c.merchant
        if sub is None:
            sub = Subscription(
                user_id=user_id,
                name=c.merchant,
                merchant_key=c.merchant,
                category=c.category,
                amount=c.amount,
                billing_cycle=c.billing_cycle,
                status="active" if c.is_active else "cancelled",
                start_date=c.first_date,
                next_renewal=c.next_renewal if c.is_active else None,
                source="detected",
                is_confirmed=False,
                confidence=Decimal(str(c.confidence)),
                detection_reason=reason,
                previous_amount=c.previous_amount,
            )
            db.add(sub)
            created += 1
        else:
            if sub.source == "detected":
                if Decimal(sub.amount) != c.amount:
                    sub.previous_amount = c.previous_amount or sub.amount
                    sub.amount = c.amount
                sub.confidence = Decimal(str(c.confidence))
                sub.detection_reason = reason
                if sub.status != "paused" and sub.cancelled_at is None:  # respect the user's choices
                    sub.status = "active" if c.is_active else "cancelled"
            if c.is_active and sub.status == "active":
                sub.next_renewal = c.next_renewal
            updated += 1
        db.flush()
        db.execute(
            update(Transaction)
            .where(Transaction.user_id == user_id, Transaction.id.in_(c.txn_ids))
            .values(subscription_id=sub.id)
        )
    db.commit()
    return {"detected": len(candidates), "created": created, "updated": updated}
