import json
import logging

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.api.deps import DB, CurrentUser
from app.core.config import settings
from app.models import ImportHistory, Transaction, UserPreference
from app.schemas import ColumnMapping, ImportPreview, ImportResult, PreviewRow
from app.services.csv_import import CsvError, ParseResult, parse_transactions, read_csv
from app.services.insights import refresh_insights
from app.services.subscriptions import run_detection

router = APIRouter(prefix="/import", tags=["import"])
log = logging.getLogger(__name__)


async def _parse_upload(
    file: UploadFile, mapping_json: str | None, amount_sign: str, date_order: str
) -> ParseResult:
    if amount_sign not in ("auto", "negative_is_spend", "positive_is_spend"):
        raise HTTPException(422, "amount_sign must be auto, negative_is_spend or positive_is_spend")
    if date_order not in ("auto", "dayfirst", "monthfirst"):
        raise HTTPException(422, "date_order must be auto, dayfirst or monthfirst")
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds {settings.MAX_UPLOAD_MB} MB")
    mapping = None
    if mapping_json:
        try:
            mapping = ColumnMapping.model_validate(json.loads(mapping_json)).model_dump()
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, f"Invalid column mapping: {exc}") from exc
    try:
        df = read_csv(content)
        if mapping:
            bad = [v for v in mapping.values() if v and v not in df.columns]
            if bad:
                raise CsvError(f"Mapped column(s) not found in file: {', '.join(bad)}")
        return parse_transactions(df, mapping, amount_sign, date_order)
    except CsvError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/preview", response_model=ImportPreview)
async def preview_import(
    user: CurrentUser,
    file: UploadFile = File(...),
    column_mapping: str | None = Form(default=None),
    amount_sign: str = Form(default="auto"),
    date_order: str = Form(default="auto"),
):
    """Parse and validate the file without storing anything."""
    res = await _parse_upload(file, column_mapping, amount_sign, date_order)
    return ImportPreview(
        filename=file.filename or "upload.csv",
        headers=res.headers,
        mapping=ColumnMapping(**res.mapping),
        amount_convention=res.amount_convention,
        total_rows=res.total_rows,
        valid_rows=len(res.transactions),
        skipped_income_rows=res.skipped_income,
        errors=res.errors[:100],
        preview=[
            PreviewRow(row=t.row, date=t.txn_date, description=t.description, merchant=t.merchant,
                       amount=t.amount, is_refund=t.is_refund)
            for t in res.transactions[:25]
        ],
    )


@router.post("", response_model=ImportResult, status_code=status.HTTP_201_CREATED)
async def import_transactions(
    db: DB,
    user: CurrentUser,
    file: UploadFile = File(...),
    column_mapping: str | None = Form(default=None),
    amount_sign: str = Form(default="auto"),
    date_order: str = Form(default="auto"),
):
    """Import transactions (skipping duplicates), then detect recurring payments and refresh insights."""
    res = await _parse_upload(file, column_mapping, amount_sign, date_order)
    if not res.transactions:
        raise HTTPException(422, "No valid transactions were found in this file.")

    prefs = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    currency = prefs.currency if prefs else "INR"
    history = ImportHistory(
        user_id=user.id,
        filename=(file.filename or "upload.csv")[:255],
        total_rows=res.total_rows,
        failed_rows=len(res.errors),
        column_mapping=res.mapping,
        errors=res.errors[:100] or None,
    )
    db.add(history)
    db.flush()

    # Insert in chunks; ON CONFLICT DO NOTHING on (user_id, dedupe_hash) makes re-imports idempotent.
    inserted = 0
    rows = [
        dict(user_id=user.id, import_id=history.id, txn_date=t.txn_date, description=t.description, merchant=t.merchant,
             amount=t.amount, currency=currency, is_refund=t.is_refund, dedupe_hash=t.dedupe_hash)
        for t in res.transactions
    ]
    for i in range(0, len(rows), 1000):
        chunk = rows[i : i + 1000]
        stmt = (
            pg_insert(Transaction)
            .values(chunk)
            .on_conflict_do_nothing(constraint="uq_transactions_user_hash")
            .returning(Transaction.id)
        )
        inserted += len(db.execute(stmt).all())
    history.imported_rows = inserted
    history.duplicate_rows = len(rows) - inserted
    db.commit()

    detection = run_detection(db, user.id)
    history.detected_subscriptions = detection["created"]
    db.commit()
    if prefs is None or prefs.insights_enabled:
        refresh_insights(db, user.id)
    log.info("import id=%s user=%s imported=%s dup=%s", history.id, user.id, inserted, history.duplicate_rows)
    return history


@router.get("/history", response_model=list[ImportResult])
def import_history(db: DB, user: CurrentUser):
    return db.scalars(
        select(ImportHistory).where(ImportHistory.user_id == user.id).order_by(ImportHistory.created_at.desc()).limit(50)
    ).all()

