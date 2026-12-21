from fastapi import APIRouter

from app.api.deps import DB, CurrentUser
from app.api.v1.subscriptions import to_out
from app.schemas import DashboardOut
from app.services.dashboard import build_dashboard

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
def dashboard(db: DB, user: CurrentUser):
    data = build_dashboard(db, user.id)
    data["recently_detected"] = [to_out(s) for s in data["recently_detected"]]
    return data
