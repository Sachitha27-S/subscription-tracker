"""Pydantic request/response schemas, grouped by domain."""
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.common import ORM, BillingCycle, Money, OptMoney, SubStatus

# ---------- auth / user ----------


class RegisterRequest(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(ORM):
    id: int
    email: str
    name: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class DeleteAccountRequest(BaseModel):
    password: str = Field(max_length=128)


class PreferencesOut(ORM):
    currency: str
    renewal_reminder_days: int
    monthly_budget: OptMoney
    email_reminders: bool
    insights_enabled: bool
    share_anonymous_analytics: bool


class PreferencesUpdate(BaseModel):
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    renewal_reminder_days: int | None = Field(default=None, ge=0, le=60)
    monthly_budget: Decimal | None = Field(default=None, ge=0, le=Decimal("1e9"))
    clear_monthly_budget: bool = False
    email_reminders: bool | None = None
    insights_enabled: bool | None = None
    share_anonymous_analytics: bool | None = None

    @field_validator("currency")
    @classmethod
    def _upper(cls, v):
        return v.upper() if v else v


# ---------- subscriptions ----------


class SubscriptionBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    category: str = Field(default="Other", max_length=60)
    amount: Decimal = Field(ge=0, le=Decimal("1e9"), decimal_places=2)
    currency: str = Field(default="INR", pattern=r"^[A-Za-z]{3}$")
    billing_cycle: BillingCycle = "monthly"
    status: SubStatus = "active"
    start_date: date | None = None
    next_renewal: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class SubscriptionCreate(SubscriptionBase):
    pass


class SubscriptionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    category: str | None = Field(default=None, max_length=60)
    amount: Decimal | None = Field(default=None, ge=0, le=Decimal("1e9"), decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    billing_cycle: BillingCycle | None = None
    status: SubStatus | None = None
    start_date: date | None = None
    next_renewal: date | None = None
    notes: str | None = Field(default=None, max_length=2000)
    is_confirmed: bool | None = None


class SubscriptionOut(ORM):
    id: int
    name: str
    category: str
    amount: Money
    currency: str
    billing_cycle: str
    status: str
    start_date: date | None
    next_renewal: date | None
    source: str
    is_confirmed: bool
    confidence: OptMoney
    detection_reason: str | None
    previous_amount: OptMoney
    notes: str | None
    created_at: datetime
    monthly_cost: Money
    annual_cost: Money
    upcoming_renewal: date | None = None


# ---------- transactions / import ----------


class TransactionOut(ORM):
    id: int
    txn_date: date
    description: str
    merchant: str
    amount: Money
    currency: str
    is_refund: bool
    subscription_id: int | None


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int


class ColumnMapping(BaseModel):
    date: str | None = None
    description: str | None = None
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None


class PreviewRow(BaseModel):
    row: int
    date: date
    description: str
    merchant: str
    amount: Money
    is_refund: bool


class ImportPreview(BaseModel):
    filename: str
    headers: list[str]
    mapping: ColumnMapping
    amount_convention: str
    total_rows: int
    valid_rows: int
    skipped_income_rows: int
    errors: list[dict]
    preview: list[PreviewRow]


class ImportResult(ORM):
    id: int
    filename: str
    status: str
    total_rows: int
    imported_rows: int
    duplicate_rows: int
    failed_rows: int
    detected_subscriptions: int
    errors: list | None
    created_at: datetime


# ---------- insights / usage / goals ----------


class InsightOut(ORM):
    id: int
    subscription_id: int | None
    kind: str
    recommendation: str
    title: str
    explanation: str
    monthly_savings: Money
    confidence: Money
    method: str
    status: str
    data: dict | None
    created_at: datetime


class UsageCreate(BaseModel):
    subscription_id: int
    used_on: date
    quantity: int = Field(default=1, ge=1, le=1000)
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    note: str | None = Field(default=None, max_length=500)


class UsageUpdate(BaseModel):
    used_on: date | None = None
    quantity: int | None = Field(default=None, ge=1, le=1000)
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    clear_duration: bool = False
    note: str | None = Field(default=None, max_length=500)


class UsageOut(ORM):
    id: int
    subscription_id: int
    used_on: date
    quantity: int
    duration_minutes: int | None
    note: str | None


class UsageStats(BaseModel):
    subscription_id: int
    name: str
    category: str
    metric: str  # "time" (duration is meaningful) or "days"
    tracked: bool
    uses_last_30_days: int
    usage_days_last_30: int
    hours_last_30_days: Money
    uses_previous_30_days: int
    monthly_cost: Money
    cost_per_use: OptMoney
    cost_per_usage_day: OptMoney
    cost_per_hour: OptMoney
    trend: str
    verdict: str


class UsageDay(BaseModel):
    date: date
    uses: int
    minutes: int


class UsagePeriod(BaseModel):
    subscription_id: int
    name: str
    category: str
    metric: str
    billing_cycle: str
    period_cost: Money
    period_start: date
    period_end: date
    anchored_on_renewal: bool
    in_progress: bool
    offset: int
    usage_days: int
    total_uses: int
    total_hours: Money
    cost_per_usage_day: OptMoney
    cost_per_hour: OptMoney
    days: list[UsageDay]
    records: list[UsageOut]


# ---------- alternatives / insight readiness ----------


class AltOption(BaseModel):
    kind: str
    title: str
    description: str
    pricing: str  # your_data | estimate | generic
    monthly_savings: OptMoney
    note: str | None


class AltUsage(BaseModel):
    level: str
    tracked: bool
    metric: str
    uses_last_30_days: int
    usage_days_last_30: int
    hours_last_30_days: Money
    cost_per_use: OptMoney
    cost_per_usage_day: OptMoney
    cost_per_hour: OptMoney


class AltItem(BaseModel):
    subscription_id: int
    name: str
    category: str
    billing_cycle: str
    amount: Money
    monthly_cost: Money
    annual_cost: Money
    next_renewal: date | None
    counted_verified_monthly: Money
    counted_estimated_monthly: Money
    usage: AltUsage
    reasons: list[str]
    options: list[AltOption]


class AltSummary(BaseModel):
    verified_monthly: Money
    estimated_monthly: Money
    verified_annual: Money
    estimated_annual: Money


class AlternativesOut(BaseModel):
    items: list[AltItem]
    summary: AltSummary
    pricing_note: str
    active_subscriptions: int
    tracked_subscriptions: int


class ReadinessCheck(BaseModel):
    key: str
    label: str
    ready: bool
    detail: str


class InsightReadiness(BaseModel):
    transactions: int
    active_subscriptions: int
    subscriptions_with_usage: int
    goals: int
    checks: list[ReadinessCheck]


class InsightSavings(BaseModel):
    verified_monthly: float
    estimated_monthly: float
    verified_annual: float
    estimated_annual: float

class GoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    target_amount: Decimal = Field(gt=0, le=Decimal("1e12"), decimal_places=2)
    current_amount: Decimal = Field(default=Decimal(0), ge=0, le=Decimal("1e12"), decimal_places=2)
    target_date: date | None = None


class GoalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    target_amount: Decimal | None = Field(default=None, gt=0, le=Decimal("1e12"), decimal_places=2)
    current_amount: Decimal | None = Field(default=None, ge=0, le=Decimal("1e12"), decimal_places=2)
    target_date: date | None = None
    clear_target_date: bool = False


class GoalContribution(BaseModel):
    amount: Decimal = Field(gt=0, le=Decimal("1e12"), decimal_places=2)


class GoalOut(ORM):
    id: int
    name: str
    target_amount: Money
    current_amount: Money
    target_date: date | None
    created_at: datetime
    remaining_amount: Money
    progress_percent: float
    is_complete: bool
    months_left: int | None
    suggested_monthly_saving: OptMoney
    subscription_savings_monthly: Money
    months_to_goal_with_subscription_savings_only: int | None
    months_to_goal_with_savings_added: int | None
    months_sooner: int | None


# ---------- dashboard ----------


class RenewalOut(BaseModel):
    subscription_id: int
    name: str
    category: str
    amount: Money
    billing_cycle: str
    renewal_date: date
    days_until: int


class CategorySlice(BaseModel):
    category: str
    monthly_amount: Money
    percent: float


class TrendPoint(BaseModel):
    month: str
    amount: Money


class DashboardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    monthly_spend: Money
    annual_spend: Money
    active_count: int
    paused_count: int
    cancelled_count: int
    upcoming_renewals: list[RenewalOut]
    renewals_within_reminder_window: int
    spending_trend: list[TrendPoint]
    category_breakdown: list[CategorySlice]
    recently_detected: list[SubscriptionOut]
    insights: list[InsightOut]
    potential_monthly_savings: Money
    potential_annual_savings: Money
    detected_needing_review: int
    has_data: bool
