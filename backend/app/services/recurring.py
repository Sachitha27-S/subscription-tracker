"""Explainable recurring-payment (subscription) detection.

This is a transparent, rule-based scorer - NOT a trained model. We have no
labelled "this is a subscription" data, so pretending to train a classifier
would be dishonest. Each candidate gets a 0-1 confidence built from four
interpretable signals, and the breakdown is returned so the UI can explain it.

    confidence = 0.40 * interval_regularity
               + 0.30 * amount_stability
               + 0.15 * history_depth
               + 0.15 * merchant_prior   (known service +, retail/food habit -)

To train a supervised model later you would need user-confirmed/rejected
detections (the `is_confirmed` flag and deleted detected subscriptions are
the natural source of labels).
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

import pandas as pd

from app.services.merchants import guess_category, is_known_service, looks_non_subscription

# cycle -> (nominal days, tolerance days)
CYCLES = {
    "weekly": (7, 2),
    "monthly": (30.4, 4),
    "quarterly": (91, 9),
    "yearly": (365, 15),
}
CYCLE_DAYS = {k: v[0] for k, v in CYCLES.items()}
MIN_CONFIDENCE = 0.6


@dataclass
class Candidate:
    merchant: str
    category: str
    billing_cycle: str
    amount: Decimal  # most recent regular charge
    previous_amount: Decimal | None
    first_date: date
    last_date: date
    next_renewal: date
    occurrences: int
    confidence: float
    reasons: list[str]
    breakdown: dict[str, float]
    is_active: bool
    txn_ids: list[int] = field(default_factory=list)


def _classify_cycle(intervals: pd.Series) -> tuple[str | None, float]:
    """Return (cycle, share of intervals within tolerance of that cycle)."""
    best, best_share = None, 0.0
    for name, (days, tol) in CYCLES.items():
        share = float(((intervals - days).abs() <= tol).mean())
        if share > best_share:
            best, best_share = name, share
    return best, best_share


def detect_recurring(rows: list[dict], today: date | None = None) -> list[Candidate]:
    """rows: dicts with id, merchant, txn_date (date), amount (Decimal, >0 spend), is_refund."""
    today = today or date.today()
    if not rows:
        return []
    df = pd.DataFrame(rows)
    df = df[~df["is_refund"]].copy()
    df["amount"] = df["amount"].astype(float)
    df["txn_date"] = pd.to_datetime(df["txn_date"])
    if df.empty:
        return []
    # "Still active" is judged against the newest transaction we have (so an old
    # statement isn't treated as if every subscription had been cancelled).
    latest_data_date = df["txn_date"].max().date()

    out: list[Candidate] = []
    for merchant, g in df.groupby("merchant"):
        g = g.sort_values("txn_date")
        # Collapse same-day duplicates (e.g. an authorisation + settlement) for interval maths.
        daily = g.groupby("txn_date", as_index=False).agg(amount=("amount", "max"), ids=("id", list))
        n = len(daily)
        if n < 2:
            continue
        intervals = daily["txn_date"].diff().dt.days.dropna()
        cycle, regularity = _classify_cycle(intervals)
        if cycle is None or regularity < 0.5:
            continue

        amounts = daily["amount"]
        median = float(amounts.median())
        within = float(((amounts - median).abs() <= 0.05 * median).mean()) if median else 0.0
        stability = within
        # A sustained step-up (price rise) still counts as stable: judge the last 2+ charges.
        last = float(amounts.iloc[-1])
        prev_amount: float | None = None
        if n >= 3 and within < 1.0:
            tail = amounts.iloc[-2:]
            if abs(tail.iloc[0] - tail.iloc[1]) <= 0.02 * tail.iloc[1] and tail.iloc[1] != amounts.iloc[0]:
                step_idx = len(amounts) - 2
                while step_idx > 0 and abs(amounts.iloc[step_idx - 1] - tail.iloc[1]) <= 0.02 * tail.iloc[1]:
                    step_idx -= 1
                before = amounts.iloc[:step_idx]
                if len(before) >= 1 and float((before.diff().abs().fillna(0) <= 0.05 * before.median()).mean()) >= 0.8:
                    prev_amount = float(before.iloc[-1])
                    stability = max(stability, 0.8)
        elif n == 2 and abs(amounts.iloc[0] - amounts.iloc[1]) > 0.05 * median:
            prev_amount = None

        depth = min(n, 6) / 6.0
        known = is_known_service(merchant)
        habit = looks_non_subscription(merchant)
        prior = 1.0 if known else (0.0 if habit else 0.5)

        conf = 0.40 * regularity + 0.30 * stability + 0.15 * depth + 0.15 * prior
        # Few charges are weak evidence unless the merchant is known.
        if n == 2 and not known:
            conf = min(conf, 0.62 if cycle in ("monthly", "weekly") and stability >= 0.99 else 0.55)
        if habit and not known:
            conf = min(conf, 0.5)
        if conf < MIN_CONFIDENCE:
            continue

        reasons = [
            f"{n} charges roughly every {CYCLE_DAYS[cycle]:.0f} days ({cycle}); "
            f"{regularity:.0%} of gaps fit that rhythm.",
            f"Amounts are stable ({stability:.0%} within 5% of {median:.2f}).",
        ]
        if prev_amount is not None:
            reasons.append(f"Price changed from {prev_amount:.2f} to {last:.2f}.")
        if known:
            reasons.append("Merchant is a well-known subscription service.")
        elif habit:
            reasons.append("Merchant looks like everyday retail/food, which lowers confidence.")

        last_date = daily["txn_date"].iloc[-1].date()
        step = timedelta(days=round(CYCLE_DAYS[cycle]))
        next_renewal = last_date + step
        # Active if the next charge isn't badly overdue relative to the data we have.
        is_active = next_renewal + step * 0.5 >= latest_data_date if cycle != "yearly" else next_renewal + timedelta(days=45) >= latest_data_date
        if not is_active:
            reasons.append(f"No charge since {last_date.isoformat()} - it may have ended.")
        else:
            while next_renewal < today:
                next_renewal += step

        out.append(
            Candidate(
                merchant=str(merchant),
                category=guess_category(str(merchant)),
                billing_cycle=cycle,
                amount=Decimal(str(round(last, 2))),
                previous_amount=Decimal(str(round(prev_amount, 2))) if prev_amount is not None else None,
                first_date=daily["txn_date"].iloc[0].date(),
                last_date=last_date,
                next_renewal=next_renewal,
                occurrences=n,
                confidence=round(conf, 3),
                reasons=reasons,
                breakdown={
                    "interval_regularity": round(regularity, 3),
                    "amount_stability": round(stability, 3),
                    "history_depth": round(depth, 3),
                    "merchant_prior": prior,
                },
                is_active=is_active,
                txn_ids=[int(i) for i in g["id"].tolist()],
            )
        )
    return sorted(out, key=lambda c: -c.confidence)
