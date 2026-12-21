from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import func, select

from app.api.deps import DB, CurrentUser
from app.models import Transaction
from app.schemas import TransactionOut, TransactionPage

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=TransactionPage)
def list_transactions(
    db: DB,
    user: CurrentUser,
    q: str | None = Query(default=None, max_length=100),
    subscription_id: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    base = select(Transaction).where(Transaction.user_id == user.id)
    if q:
        base = base.where(Transaction.description.ilike(f"%{q}%") | Transaction.merchant.ilike(f"%{q}%"))
    if subscription_id:
        base = base.where(Transaction.subscription_id == subscription_id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = db.scalars(
        base.order_by(Transaction.txn_date.desc(), Transaction.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return TransactionPage(items=[TransactionOut.model_validate(t) for t in items], total=total, page=page, page_size=page_size)


@router.delete("/{txn_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(txn_id: int, db: DB, user: CurrentUser):
    txn = db.scalar(select(Transaction).where(Transaction.id == txn_id, Transaction.user_id == user.id))
    if not txn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transaction not found")
    db.delete(txn)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
