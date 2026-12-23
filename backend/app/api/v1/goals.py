from decimal import Decimal

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from app.api.deps import DB, CurrentUser
from app.models import Insight, SavingsGoal
from app.schemas import GoalContribution, GoalCreate, GoalOut, GoalUpdate
from app.services.goals import goal_view
from app.services.insights import potential_monthly_savings, recompute_insights

router = APIRouter(prefix="/goals", tags=["goals"])


def _savings(db, user_id: int) -> Decimal:
    items = db.scalars(select(Insight).where(Insight.user_id == user_id, Insight.status == "active")).all()
    return potential_monthly_savings(list(items))


def _out(goal: SavingsGoal, savings: Decimal) -> dict:
    return {
        **{c.name: getattr(goal, c.name) for c in SavingsGoal.__table__.columns},
        **goal_view(goal, savings),
    }


def _owned(db, user_id: int, goal_id: int) -> SavingsGoal:
    g = db.scalar(select(SavingsGoal).where(SavingsGoal.id == goal_id, SavingsGoal.user_id == user_id))
    if not g:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Goal not found")
    return g


@router.get("", response_model=list[GoalOut])
def list_goals(db: DB, user: CurrentUser):
    s = _savings(db, user.id)
    goals = db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user.id).order_by(SavingsGoal.created_at)).all()
    return [_out(g, s) for g in goals]


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(body: GoalCreate, db: DB, user: CurrentUser):
    g = SavingsGoal(user_id=user.id, **body.model_dump())
    db.add(g)
    db.commit()
    recompute_insights(db, user.id)
    return _out(g, _savings(db, user.id))


@router.get("/{goal_id}", response_model=GoalOut)
def get_goal(goal_id: int, db: DB, user: CurrentUser):
    return _out(_owned(db, user.id, goal_id), _savings(db, user.id))


@router.patch("/{goal_id}", response_model=GoalOut)
def update_goal(goal_id: int, body: GoalUpdate, db: DB, user: CurrentUser):
    g = _owned(db, user.id, goal_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.pop("clear_target_date", False):
        g.target_date = None
        changes.pop("target_date", None)
    for k, v in changes.items():
        if v is None and k != "target_date":
            raise HTTPException(422, f"{k} cannot be null")
        setattr(g, k, v)
    db.commit()
    recompute_insights(db, user.id)
    return _out(g, _savings(db, user.id))


@router.post("/{goal_id}/contribute", response_model=GoalOut)
def contribute(goal_id: int, body: GoalContribution, db: DB, user: CurrentUser):
    g = _owned(db, user.id, goal_id)
    g.current_amount = Decimal(g.current_amount) + body.amount
    db.commit()
    recompute_insights(db, user.id)
    return _out(g, _savings(db, user.id))


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(goal_id: int, db: DB, user: CurrentUser):
    db.delete(_owned(db, user.id, goal_id))
    db.commit()
    recompute_insights(db, user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

