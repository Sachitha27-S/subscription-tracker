from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from app.api.deps import DB, CurrentUser
from app.core.security import hash_password, verify_password
from app.models import ImportHistory, Insight, SavingsGoal, Subscription, Transaction, UsageRecord, UserPreference
from app.schemas import (
    DeleteAccountRequest,
    PasswordChange,
    PreferencesOut,
    PreferencesUpdate,
    ProfileUpdate,
    UserOut,
)

router = APIRouter(prefix="/settings", tags=["settings"])


def _prefs(db, user) -> UserPreference:
    p = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if p is None:
        p = UserPreference(user_id=user.id)
        db.add(p)
        db.flush()
    return p


@router.get("/preferences", response_model=PreferencesOut)
def get_preferences(db: DB, user: CurrentUser):
    p = _prefs(db, user)
    db.commit()
    return p


@router.patch("/preferences", response_model=PreferencesOut)
def update_preferences(body: PreferencesUpdate, db: DB, user: CurrentUser):
    p = _prefs(db, user)
    changes = body.model_dump(exclude_unset=True)
    if changes.pop("clear_monthly_budget", False):
        p.monthly_budget = None
        changes.pop("monthly_budget", None)
    for k, v in changes.items():
        if v is None and k != "monthly_budget":
            continue
        setattr(p, k, v)
    db.commit()
    return p


@router.patch("/profile", response_model=UserOut)
def update_profile(body: ProfileUpdate, db: DB, user: CurrentUser):
    from app.models import User

    if body.email and body.email.lower() != user.email:
        if db.scalar(select(User).where(User.email == body.email.lower())):
            raise HTTPException(status.HTTP_409_CONFLICT, "That email is already in use")
        user.email = body.email.lower()
    if body.name:
        user.name = body.name.strip()
    db.commit()
    return user


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(body: PasswordChange, db: DB, user: CurrentUser):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/export")
def export_data(db: DB, user: CurrentUser):
    """Privacy: download everything stored about you as JSON."""

    def rows(model):
        cols = [c.name for c in model.__table__.columns]
        items = db.scalars(select(model).where(model.user_id == user.id)).all()
        return [{c: (v.isoformat() if hasattr(v, "isoformat") else float(v) if hasattr(v, "as_tuple") else v)
                 for c in cols for v in [getattr(i, c)]} for i in items]

    return {
        "profile": {"name": user.name, "email": user.email, "created_at": user.created_at.isoformat()},
        "subscriptions": rows(Subscription),
        "transactions": rows(Transaction),
        "savings_goals": rows(SavingsGoal),
        "usage_records": rows(UsageRecord),
        "import_history": rows(ImportHistory),
        "insights": rows(Insight),
    }


@router.delete("/transactions", status_code=status.HTTP_204_NO_CONTENT)
def clear_transaction_data(db: DB, user: CurrentUser):
    """Privacy: delete imported transactions, detected subscriptions' links and import history."""
    from sqlalchemy import delete

    db.execute(delete(Transaction).where(Transaction.user_id == user.id))
    db.execute(delete(ImportHistory).where(ImportHistory.user_id == user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/delete-account", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(body: DeleteAccountRequest, db: DB, user: CurrentUser):
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password is incorrect")
    db.delete(user)  # all child rows are removed by ON DELETE CASCADE
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
