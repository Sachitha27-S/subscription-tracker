"""Per-subscription review cards for the Alternatives page.

A subscription only appears here when there is a data-based reason to review it. Options are
labelled by how trustworthy their numbers are:

  your_data - arithmetic on the user's own charges (e.g. cancelling frees exactly what they pay)
  estimate  - an assumption, spelled out in `note` (never presented as a quote)
  generic   - guidance with no number; Worthly has NO live price data and does not invent any
"""
from datetime import date
from decimal import Decimal
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Insight, Subscription
from app.services.merchants import ALTERNATIVES, FAMILY_SHARE_SERVICES
from app.services.insights import savings_breakdown
from app.services.subscriptions import annual_cost, effective_next_renewal, monthly_cost
from app.services.usage import usage_summaries

PRICING_NOTE = (
    "Worthly has no live pricing data. \"Your data\" figures are arithmetic on charges you've imported or entered; "
    "\"Estimate\" figures rest on the assumption stated next to them; \"General guidance\" has no number because plan prices "
    "vary by provider and country."
)


def _level(u: dict) -> str:
    if not u["tracked"]:
        return "unknown"
    n = u["uses_last_30_days"]
    return "unused" if n == 0 else "low" if n <= 2 else "moderate" if n <= 8 else "high"


def _fmt(x) -> str:
    return f"{Decimal(x):,.2f}"


def build_alternatives(db: Session, user_id: int, today: date | None = None) -> dict:
    today = today or date.today()
    subs = db.scalars(select(Subscription).where(Subscription.user_id == user_id, Subscription.status == "active")).all()
    insights = db.scalars(select(Insight).where(Insight.user_id == user_id, Insight.status == "active")).all()
    by_sub: dict[int, list[Insight]] = {}
    for i in insights:
        for sid in ((i.data or {}).get("subscription_ids") or ([i.subscription_id] if i.subscription_id else [])):
            by_sub.setdefault(sid, []).append(i)
    med = Decimal(str(median([float(monthly_cost(s)) for s in subs]))) if subs else Decimal(0)

    items = []
    usage = usage_summaries(db, user_id, subs, today)
    for s in subs:
        u = usage[s.id]
        level, cost = _level(u), monthly_cost(s)
        mine = {i.kind: i for i in by_sub.get(s.id, [])}
        reasons: list[str] = []
        options: list[dict] = []

        if level == "unused":
            reasons.append(f"No usage logged in the last 30 days, but it costs {_fmt(cost)}/month.")
            options.append(dict(kind="cancel", title=f"Cancel {s.name}", pricing="your_data", monthly_savings=cost,
                                description=f"Frees exactly what you pay now: {_fmt(cost)}/month ({_fmt(cost * 12)}/year).", note=None))
            options.append(dict(kind="pause", title="Pause it until you need it", pricing="your_data", monthly_savings=cost,
                                description="If the provider lets you pause, you save the full amount for as long as it's paused.", note=None))
        elif level == "low":
            reasons.append(f"Only {u['uses_last_30_days']} use(s) in 30 days - about {_fmt(u['cost_per_use'])} per use.")
            options.append(dict(kind="pause", title="Pause it until you need it", pricing="your_data", monthly_savings=cost,
                                description="While paused you save the full amount; resume when usage picks up.", note=None))
            options.append(dict(kind="cheaper_plan", title="Move to a cheaper plan", pricing="estimate", monthly_savings=(cost / 2).quantize(Decimal("0.01")),
                                description="A lower tier may cover this level of use.",
                                note="Assumes a plan about half the price. Check the provider's real prices; you can enter one below to see an exact figure."))

        inc = mine.get("price_increase")
        if inc:
            reasons.append(f"Its price rose from {_fmt(s.previous_amount)} to {_fmt(s.amount)}.")
            options.append(dict(kind="compare", title="Compare plans after the price rise", pricing="generic", monthly_savings=None,
                                description="Check whether a cheaper tier or discounted annual billing exists - and whether it's still worth it at the new price.", note=None))

        ov = mine.get("overlap")
        if ov and (ov.data or {}).get("suggested_drop") == s.id:
            others = [x for x in (ov.data or {}).get("supporting", []) if x["label"] != s.name]
            reasons.append(f"It overlaps with other {s.category.lower()} services ({', '.join(x['label'] for x in others)}).")
            options.append(dict(kind="drop_overlap", title=f"Drop {s.name} and keep the others", pricing="your_data", monthly_savings=cost,
                                description=f"{s.name} is the {'least-used' if level != 'unknown' else 'cheapest'} of the overlapping group.",
                                note="Only worth it if you genuinely don't need both; not counted in the verified total."))

        known = ALTERNATIVES.get(s.name)
        is_high_cost = len(subs) >= 3 and level == "unknown" and cost >= med * Decimal("1.5") and cost > 0
        if is_high_cost:
            reasons.append(f"It's one of your costliest subscriptions ({_fmt(cost)}/month) and you haven't logged any usage to show its value.")
        if reasons and level != "unused":
            if known:
                options.append(dict(kind="cheaper_plan", title="Look for a cheaper plan", pricing="generic", monthly_savings=None, description=known, note=None))
            if s.name in FAMILY_SHARE_SERVICES:
                options.append(dict(kind="shared_plan", title="Share a family/duo plan", pricing="generic", monthly_savings=None,
                                    description="If you can split a family or duo plan with people you trust, the per-person cost is usually lower.", note=None))
        if reasons and level in ("moderate", "high") and s.billing_cycle == "monthly":
            options.append(dict(kind="annual_billing", title="Ask about annual billing", pricing="generic", monthly_savings=None,
                                description="You use this regularly, so a discounted annual plan could make sense if the provider offers one.", note=None))

        if not reasons:
            continue
        renewal = effective_next_renewal(s, today)
        own = savings_breakdown(by_sub.get(s.id, []))  # what THIS subscription contributes to the headline totals
        items.append(dict(
            counted_verified_monthly=own["verified_monthly"], counted_estimated_monthly=own["estimated_monthly"],
            subscription_id=s.id, name=s.name, category=s.category, billing_cycle=s.billing_cycle, amount=s.amount,
            monthly_cost=cost, annual_cost=annual_cost(s), next_renewal=renewal,
            usage=dict(level=level, tracked=u["tracked"], metric=u["metric"], uses_last_30_days=u["uses_last_30_days"],
                       usage_days_last_30=u["usage_days_last_30"], hours_last_30_days=u["hours_last_30_days"],
                       cost_per_use=u["cost_per_use"], cost_per_usage_day=u["cost_per_usage_day"], cost_per_hour=u["cost_per_hour"]),
            reasons=reasons, options=options,
        ))

    # Order: biggest money first, then everything else.
    items.sort(key=lambda it: -max([Decimal(o["monthly_savings"]) for o in it["options"] if o["monthly_savings"] is not None] or [Decimal(0)]))
    b = savings_breakdown(insights)  # same numbers as the dashboard, so nothing is double counted or inconsistent
    return {
        "items": items,
        "summary": {"verified_monthly": b["verified_monthly"], "estimated_monthly": b["estimated_monthly"],
                    "verified_annual": b["verified_monthly"] * 12, "estimated_annual": b["estimated_monthly"] * 12},
        "pricing_note": PRICING_NOTE,
        "active_subscriptions": len(subs),
        "tracked_subscriptions": sum(1 for it in items if it["usage"]["tracked"]),
    }
