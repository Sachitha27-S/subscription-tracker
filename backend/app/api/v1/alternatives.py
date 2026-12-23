from fastapi import APIRouter

from app.api.deps import DB, CurrentUser
from app.schemas import AlternativesOut
from app.services.alternatives import build_alternatives

router = APIRouter(prefix="/alternatives", tags=["alternatives"])


@router.get("", response_model=AlternativesOut)
def alternatives(db: DB, user: CurrentUser):
    """Review cards for the signed-in user's own active subscriptions (empty when nothing warrants review)."""
    return build_alternatives(db, user.id)
