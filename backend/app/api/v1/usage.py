from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select

from app.api.deps import DB, CurrentUser
from app.models import Subscription, UsageRecord
from app.schemas import UsageCreate, UsageOut, UsagePeriod, UsageStats, UsageUpdate
from app.services.insights import recompute_insights
from app.services.usage import period_summary, usage_summaries

router = APIRouter(prefix="/usage", tags=["usage"])


def _verdict(u: dict) -> str:
    if not u["tracked"]:
        return "No usage recorded yet"
    n = u["uses_last_30_days"]
    if n == 0:
        return "Unused in the last 30 days"
    if n <= 2:
        return "Low value - barely used"
    return "Actively used"


def _owned_sub(db, user_id: int, sub_id: int) -> Subscription:
    sub = db.scalar(select(Subscription).where(Subscription.id == sub_id, Subscription.user_id == user_id))
    if not sub:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subscription not found")
    return sub


def _owned_record(db, user_id: int, usage_id: int) -> UsageRecord:
    rec = db.scalar(select(UsageRecord).where(UsageRecord.id == usage_id, UsageRecord.user_id == user_id))
    if not rec:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usage record not found")
    return rec


@router.get("/stats", response_model=list[UsageStats])
def stats(db: DB, user: CurrentUser):
    """Rolling 30-day usage per active subscription."""
    subs = db.scalars(
        select(Subscription).where(Subscription.user_id == user.id, Subscription.status == "active").order_by(Subscription.name)
    ).all()
    out = []
    summaries = usage_summaries(db, user.id, list(subs))
    for s in subs:
        u = summaries[s.id]
        out.append(UsageStats(subscription_id=s.id, name=s.name, category=s.category, verdict=_verdict(u), **u))
    return out


@router.get("/period/{subscription_id}", response_model=UsagePeriod)
def period(subscription_id: int, db: DB, user: CurrentUser, offset: int = Query(default=0, le=0, ge=-60)):
    """Usage for one billing period of one subscription (offset 0 = current period, -1 = previous, ...)."""
    sub = _owned_sub(db, user.id, subscription_id)
    return period_summary(db, user.id, sub, offset)


@router.get("", response_model=list[UsageOut])
def list_usage(
    db: DB, user: CurrentUser, subscription_id: int | None = None, days: int = Query(default=90, ge=1, le=730)
):
    stmt = select(UsageRecord).where(UsageRecord.user_id == user.id, UsageRecord.used_on >= date.today() - timedelta(days=days))
    if subscription_id:
        stmt = stmt.where(UsageRecord.subscription_id == subscription_id)
    return db.scalars(stmt.order_by(UsageRecord.used_on.desc(), UsageRecord.id.desc())).all()


@router.post("", response_model=UsageOut, status_code=status.HTTP_201_CREATED)
def record_usage(body: UsageCreate, db: DB, user: CurrentUser):
    _owned_sub(db, user.id, body.subscription_id)
    if body.used_on > date.today():
        raise HTTPException(422, "Usage date cannot be in the future")
    rec = UsageRecord(user_id=user.id, **body.model_dump())
    db.add(rec)
    db.commit()
    recompute_insights(db, user.id)
    return rec


@router.patch("/{usage_id}", response_model=UsageOut)
def update_usage(usage_id: int, body: UsageUpdate, db: DB, user: CurrentUser):
    rec = _owned_record(db, user.id, usage_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.pop("clear_duration", False):
        rec.duration_minutes = None
        changes.pop("duration_minutes", None)
    if "used_on" in changes:
        if changes["used_on"] is None:
            raise HTTPException(422, "used_on cannot be null")
        if changes["used_on"] > date.today():
            raise HTTPException(422, "Usage date cannot be in the future")
    if "quantity" in changes and changes["quantity"] is None:
        raise HTTPException(422, "quantity cannot be null")
    for k, v in changes.items():
        setattr(rec, k, v)
    db.commit()
    recompute_insights(db, user.id)
    return rec


@router.delete("/{usage_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_usage(usage_id: int, db: DB, user: CurrentUser):
    db.delete(_owned_record(db, user.id, usage_id))
    db.commit()
    recompute_insights(db, user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
