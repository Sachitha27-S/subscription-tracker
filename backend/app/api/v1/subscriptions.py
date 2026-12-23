from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select

from app.api.deps import DB, CurrentUser
from app.models import Subscription
from app.schemas import SubscriptionCreate, SubscriptionOut, SubscriptionUpdate
from app.services.insights import recompute_insights
from app.services.subscriptions import annual_cost, effective_next_renewal, monthly_cost

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


def to_out(s: Subscription) -> dict:
    return {
        **{c.name: getattr(s, c.name) for c in Subscription.__table__.columns},
        "monthly_cost": monthly_cost(s),
        "annual_cost": annual_cost(s),
        "upcoming_renewal": effective_next_renewal(s),
    }


def _get_owned(db, user_id: int, sub_id: int) -> Subscription:
    sub = db.scalar(select(Subscription).where(Subscription.id == sub_id, Subscription.user_id == user_id))
    if not sub:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subscription not found")
    return sub


@router.get("", response_model=list[SubscriptionOut])
def list_subscriptions(
    db: DB,
    user: CurrentUser,
    q: str | None = Query(default=None, max_length=100),
    status_: Literal["active", "paused", "cancelled"] | None = Query(default=None, alias="status"),
    category: str | None = None,
    billing_cycle: Literal["weekly", "monthly", "quarterly", "yearly"] | None = None,
    sort: Literal["name", "amount", "renewal", "recent"] = "name",
):
    stmt = select(Subscription).where(Subscription.user_id == user.id)
    if q:
        stmt = stmt.where(Subscription.name.ilike(f"%{q.replace('%', '').replace('_', '')}%"))
    if status_:
        stmt = stmt.where(Subscription.status == status_)
    if category:
        stmt = stmt.where(Subscription.category == category)
    if billing_cycle:
        stmt = stmt.where(Subscription.billing_cycle == billing_cycle)
    subs = list(db.scalars(stmt))
    if sort == "amount":
        subs.sort(key=lambda s: -monthly_cost(s))
    elif sort == "renewal":
        subs.sort(key=lambda s: (effective_next_renewal(s) or date.max))
    elif sort == "recent":
        subs.sort(key=lambda s: s.created_at, reverse=True)
    else:
        subs.sort(key=lambda s: s.name.lower())
    return [to_out(s) for s in subs]


@router.post("", response_model=SubscriptionOut, status_code=status.HTTP_201_CREATED)
def create_subscription(body: SubscriptionCreate, db: DB, user: CurrentUser):
    data = body.model_dump()
    data["currency"] = data["currency"].upper()
    sub = Subscription(user_id=user.id, source="manual", is_confirmed=True, **data)
    if sub.status == "cancelled":
        from datetime import datetime, timezone

        sub.cancelled_at = datetime.now(timezone.utc)
    db.add(sub)
    db.commit()
    recompute_insights(db, user.id)
    return to_out(sub)


@router.get("/{sub_id}", response_model=SubscriptionOut)
def get_subscription(sub_id: int, db: DB, user: CurrentUser):
    return to_out(_get_owned(db, user.id, sub_id))


@router.patch("/{sub_id}", response_model=SubscriptionOut)
def update_subscription(sub_id: int, body: SubscriptionUpdate, db: DB, user: CurrentUser):
    from datetime import datetime, timezone

    sub = _get_owned(db, user.id, sub_id)
    changes = body.model_dump(exclude_unset=True)
    if "currency" in changes and changes["currency"]:
        changes["currency"] = changes["currency"].upper()
    for k in ("name", "amount", "billing_cycle", "status"):  # non-nullable columns
        if k in changes and changes[k] is None:
            raise HTTPException(422, f"{k} cannot be null")
    if "amount" in changes and changes["amount"] is not None and changes["amount"] != sub.amount:
        sub.previous_amount = sub.amount
    if changes.get("status") == "cancelled" and sub.status != "cancelled":
        sub.cancelled_at = datetime.now(timezone.utc)
    elif changes.get("status") in ("active", "paused"):
        sub.cancelled_at = None
    for k, v in changes.items():
        setattr(sub, k, v)
    if sub.source == "detected" and sub.is_confirmed is False and changes:
        sub.is_confirmed = True  # editing a detected subscription implies the user reviewed it
    db.commit()
    recompute_insights(db, user.id)
    return to_out(sub)


@router.delete("/{sub_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subscription(sub_id: int, db: DB, user: CurrentUser):
    db.delete(_get_owned(db, user.id, sub_id))
    db.commit()
    recompute_insights(db, user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


