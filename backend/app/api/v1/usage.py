from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select

from app.api.deps import DB, CurrentUser
from app.models import Subscription, UsageRecord
from app.schemas import UsageCreate, UsageOut, UsageStats
from app.services.usage import usage_summary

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


@router.get("/stats", response_model=list[UsageStats])
def stats(db: DB, user: CurrentUser):
    subs = db.scalars(
        select(Subscription).where(Subscription.user_id == user.id, Subscription.status == "active").order_by(Subscription.name)
    ).all()
    out = []
    for s in subs:
        u = usage_summary(db, user.id, s)
        out.append(UsageStats(subscription_id=s.id, name=s.name, verdict=_verdict(u), **u))
    return out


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
    sub = db.scalar(select(Subscription).where(Subscription.id == body.subscription_id, Subscription.user_id == user.id))
    if not sub:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subscription not found")
    if body.used_on > date.today():
        raise HTTPException(422, "Usage date cannot be in the future")
    rec = UsageRecord(user_id=user.id, **body.model_dump())
    db.add(rec)
    db.commit()
    return rec


@router.delete("/{usage_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_usage(usage_id: int, db: DB, user: CurrentUser):
    rec = db.scalar(select(UsageRecord).where(UsageRecord.id == usage_id, UsageRecord.user_id == user.id))
    if not rec:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usage record not found")
    db.delete(rec)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

