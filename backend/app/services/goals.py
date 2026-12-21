import math
from datetime import date
from decimal import Decimal

from app.models import SavingsGoal


def goal_view(goal: SavingsGoal, monthly_savings: Decimal, today: date | None = None) -> dict:
    """Derived goal numbers. `monthly_savings` = evidence-backed subscription savings per month."""
    today = today or date.today()
    target, current = Decimal(goal.target_amount), Decimal(goal.current_amount)
    remaining = max(target - current, Decimal(0))
    progress = float(min(current / target, 1) * 100) if target else 0.0

    months_left = None
    suggested = None
    if goal.target_date and remaining > 0:
        months_left = max(1, math.ceil((goal.target_date - today).days / 30.4375)) if goal.target_date > today else 0
        suggested = (remaining / months_left).quantize(Decimal("0.01")) if months_left else remaining

    savings_only = math.ceil(remaining / monthly_savings) if monthly_savings > 0 and remaining > 0 else None
    with_savings = months_sooner = None
    if suggested is not None and months_left:
        with_savings = math.ceil(remaining / (suggested + monthly_savings))
        months_sooner = max(months_left - with_savings, 0)

    return {
        "remaining_amount": remaining,
        "progress_percent": round(progress, 1),
        "is_complete": remaining == 0,
        "months_left": months_left,
        "suggested_monthly_saving": suggested,
        "subscription_savings_monthly": monthly_savings,
        "months_to_goal_with_subscription_savings_only": savings_only,
        "months_to_goal_with_savings_added": with_savings,
        "months_sooner": months_sooner,
    }
