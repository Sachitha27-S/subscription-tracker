from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import DB, CurrentUser
from app.models import Insight
from app.schemas import InsightOut, InsightReadiness, InsightSavings
from app.services.insights import readiness, refresh_insights, savings_breakdown
from app.services.subscriptions import run_detection

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("", response_model=list[InsightOut])
def list_insights(db: DB, user: CurrentUser):
    return db.scalars(
        select(Insight).where(Insight.user_id == user.id, Insight.status == "active").order_by(
            Insight.monthly_savings.desc(), Insight.confidence.desc()
        )
    ).all()


@router.post("/refresh", response_model=list[InsightOut])
def refresh(db: DB, user: CurrentUser):
    """Re-run recurring detection and regenerate insights from current data."""
    run_detection(db, user.id)
    return refresh_insights(db, user.id)


@router.get("/status", response_model=InsightReadiness)
def data_status(db: DB, user: CurrentUser):
    """Which analyses have enough data, and what is still missing."""
    return readiness(db, user.id)


@router.get("/savings", response_model=InsightSavings)
def savings_summary(db: DB, user: CurrentUser):
    items = db.scalars(select(Insight).where(Insight.user_id == user.id, Insight.status == "active")).all()
    b = savings_breakdown(list(items))
    return InsightSavings(
        verified_monthly=float(b["verified_monthly"]), estimated_monthly=float(b["estimated_monthly"]),
        verified_annual=float(b["verified_monthly"] * 12), estimated_annual=float(b["estimated_monthly"] * 12),
    )


@router.post("/{insight_id}/dismiss", response_model=InsightOut)
def dismiss(insight_id: int, db: DB, user: CurrentUser):
    ins = db.scalar(select(Insight).where(Insight.id == insight_id, Insight.user_id == user.id))
    if not ins:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Insight not found")
    ins.status = "dismissed"
    db.commit()
    return ins
