"""Safe, tolerant parsing of bank-statement CSV files into normalised transactions.

Nothing here executes file content; the file is only read as text by pandas,
size/row limits are enforced, and every row either becomes a ParsedTransaction
or a human-readable error.
"""
import hashlib
import io
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

import pandas as pd

from app.services.merchants import clean_description, normalize_merchant

MAX_ROWS = 50_000

COLUMN_HINTS: dict[str, tuple[str, ...]] = {
    "date": ("transaction date", "txn date", "posting date", "post date", "value date", "booking date", "date"),
    "description": ("description", "narration", "details", "transaction details", "merchant", "payee",
                    "particulars", "memo", "name", "remarks", "reference"),
    "amount": ("amount", "amt", "transaction amount", "value"),
    "debit": ("debit", "withdrawal", "withdrawals", "withdrawal amt", "debit amount", "paid out", "dr"),
    "credit": ("credit", "deposit", "deposits", "deposit amt", "credit amount", "paid in", "cr"),
}
REFUND_WORDS = ("REFUND", "REVERSAL", "REVERSED", "CHARGEBACK", "CASHBACK", "RETURN")


class CsvError(ValueError):
    """The file cannot be parsed at all (as opposed to individual bad rows)."""


@dataclass
class ParsedTransaction:
    row: int
    txn_date: date
    description: str
    merchant: str
    amount: Decimal  # positive = spend, negative = refund
    is_refund: bool
    dedupe_hash: str = ""


@dataclass
class ParseResult:
    headers: list[str]
    mapping: dict[str, str | None]
    transactions: list[ParsedTransaction] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    skipped_income: int = 0
    total_rows: int = 0
    amount_convention: str = ""


def read_csv(content: bytes) -> pd.DataFrame:
    if not content.strip():
        raise CsvError("The file is empty.")
    text = None
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeError:
            continue
    if text is None:
        raise CsvError("Could not decode the file as text.")
    if "\x00" in text:
        raise CsvError("This does not look like a CSV text file.")
    # Many bank exports have a preamble before the header row; find the real header.
    lines = text.splitlines()
    header_idx = 0
    for i, line in enumerate(lines[:30]):
        low = line.lower()
        if "date" in low and any(k in low for k in ("amount", "debit", "credit", "withdraw", "description", "narration", "details")):
            header_idx = i
            break
    body = "\n".join(lines[header_idx:])
    try:
        df = pd.read_csv(io.StringIO(body), sep=None, engine="python", dtype=str, skip_blank_lines=True,
                         on_bad_lines="skip", keep_default_na=False)
    except Exception as exc:  # noqa: BLE001
        raise CsvError(f"Could not read CSV: {exc}") from exc
    df.columns = [str(c).strip() for c in df.columns]
    df = df.loc[:, [c for c in df.columns if c and not c.lower().startswith("unnamed")]]
    if df.empty:
        raise CsvError("The CSV has a header but no data rows.")
    if len(df) > MAX_ROWS:
        raise CsvError(f"Too many rows ({len(df)}). The limit is {MAX_ROWS}.")
    return df


def detect_mapping(headers: list[str]) -> dict[str, str | None]:
    lowered = {h: h.lower().strip() for h in headers}
    mapping: dict[str, str | None] = {k: None for k in COLUMN_HINTS}
    used: set[str] = set()
    for field_name, hints in COLUMN_HINTS.items():
        for hint in hints:  # earlier hints are more specific
            for h, low in lowered.items():
                if h not in used and low == hint:
                    mapping[field_name] = h
                    used.add(h)
                    break
            if mapping[field_name]:
                break
        if not mapping[field_name]:
            for hint in hints:
                if len(hint) < 4:
                    continue
                for h, low in lowered.items():
                    if h not in used and hint in low:
                        mapping[field_name] = h
                        used.add(h)
                        break
                if mapping[field_name]:
                    break
    return mapping


_AMT_CLEAN = re.compile(r"[^\d.,\-()]")


def parse_amount(raw: str) -> Decimal | None:
    s = (raw or "").strip()
    if not s:
        return None
    upper = s.upper()
    neg = s.startswith("(") and s.endswith(")") or "-" in s or upper.endswith("DR")
    pos_marker = upper.endswith("CR")
    s = _AMT_CLEAN.sub("", s).replace("(", "").replace(")", "").replace("-", "")
    if not s:
        return None
    # Decide decimal separator: the last separator followed by 1-2 digits is decimal.
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".") if re.search(r",\d{1,2}$", s) else s.replace(",", "")
    try:
        val = Decimal(s)
    except InvalidOperation:
        return None
    if neg and not pos_marker:
        val = -val
    return val


def _parse_dates(series: pd.Series, preference: str) -> pd.Series:
    vals = series.astype(str).str.strip()
    sample = vals[vals != ""].head(500)
    dayfirst = preference != "monthfirst"
    if preference == "auto":
        first = pd.to_numeric(sample.str.extract(r"^(\d{1,2})[/\-.]\d{1,2}[/\-.]\d{2,4}")[0], errors="coerce")
        second = pd.to_numeric(sample.str.extract(r"^\d{1,2}[/\-.](\d{1,2})[/\-.]\d{2,4}")[0], errors="coerce")
        if (first > 12).any():
            dayfirst = True
        elif (second > 12).any():
            dayfirst = False
        else:
            dayfirst = True  # ambiguous: default to day-first; the preview lets users override
    iso = vals.str.match(r"^\d{4}-\d{2}-\d{2}")
    out = pd.Series(pd.NaT, index=vals.index, dtype="datetime64[ns]")
    if iso.any():
        out[iso] = pd.to_datetime(vals[iso].str[:10], format="%Y-%m-%d", errors="coerce")
    rest = ~iso
    if rest.any():
        out[rest] = pd.to_datetime(vals[rest], dayfirst=dayfirst, errors="coerce", format="mixed")
    return out


INCOME_WORDS = ("SALARY", "PAYROLL", "INTEREST", "DEPOSIT", "CREDIT", "REFUND", "REVERSAL", "CASHBACK", "DIVIDEND",
                "TRANSFER FROM", "RECEIVED")


def _guess_spend_is_negative(df: pd.DataFrame, mapping: dict) -> bool:
    """Vote on the sign convention. Debit-style exports use negative numbers for spending,
    credit-card exports use positive. Rows whose description looks like income/refunds vote
    for the opposite sign, which resolves mixed statements."""
    neg_votes = pos_votes = 0
    for raw, desc in zip(df[mapping["amount"]], df[mapping["description"]]):
        amt = parse_amount(str(raw))
        if amt is None or amt == 0:
            continue
        income_like = any(w in str(desc).upper() for w in INCOME_WORDS)
        spend_sign_negative = (amt < 0) != income_like  # negative non-income, or positive income
        neg_votes += spend_sign_negative
        pos_votes += not spend_sign_negative
    return neg_votes >= pos_votes if (neg_votes or pos_votes) else True


def make_hash(txn_date: date, amount: Decimal, description: str, occurrence: int) -> str:
    raw = f"{txn_date.isoformat()}|{amount:.2f}|{clean_description(description)}|{occurrence}"
    return hashlib.sha256(raw.encode()).hexdigest()


def parse_transactions(
    df: pd.DataFrame,
    mapping: dict[str, str | None] | None = None,
    amount_sign: str = "auto",  # auto | negative_is_spend | positive_is_spend
    date_order: str = "auto",  # auto | dayfirst | monthfirst
) -> ParseResult:
    headers = list(df.columns)
    mapping = {**detect_mapping(headers), **{k: v for k, v in (mapping or {}).items() if v}}
    result = ParseResult(headers=headers, mapping=mapping, total_rows=len(df))

    for key in ("date", "description"):
        if not mapping.get(key) or mapping[key] not in df.columns:
            raise CsvError(f"Could not find a '{key}' column. Map it manually.")
    has_amount = mapping.get("amount") in df.columns if mapping.get("amount") else False
    has_split = (mapping.get("debit") in df.columns) if mapping.get("debit") else False
    if not has_amount and not has_split:
        raise CsvError("Could not find an amount (or debit/credit) column. Map it manually.")

    dates = _parse_dates(df[mapping["date"]], date_order)

    # Work out the sign convention once for the whole file.
    spend_is_negative = amount_sign == "negative_is_spend"
    if has_amount and not has_split:
        if amount_sign == "auto":
            spend_is_negative = _guess_spend_is_negative(df, mapping)
        result.amount_convention = "negative_is_spend" if spend_is_negative else "positive_is_spend"
    else:
        result.amount_convention = "debit_credit_columns"

    seen: Counter = Counter()
    for pos, (idx, row) in enumerate(df.iterrows()):
        line = pos + 2  # +1 header, +1 for 1-based
        desc = str(row[mapping["description"]]).strip()
        d = dates.iloc[pos]
        if pd.isna(d):
            result.errors.append({"row": line, "error": f"Unrecognised date '{row[mapping['date']]}'"})
            continue
        if not desc:
            result.errors.append({"row": line, "error": "Missing description"})
            continue

        spend: Decimal | None = None
        if has_split:
            debit = parse_amount(str(row[mapping["debit"]]))
            credit = parse_amount(str(row[mapping["credit"]])) if mapping.get("credit") in df.columns else None
            if debit and abs(debit) > 0:
                spend = abs(debit)
            elif credit and abs(credit) > 0:
                spend = -abs(credit)
            else:
                result.errors.append({"row": line, "error": "No debit or credit amount"})
                continue
        else:
            amt = parse_amount(str(row[mapping["amount"]]))
            if amt is None:
                result.errors.append({"row": line, "error": f"Invalid amount '{row[mapping['amount']]}'"})
                continue
            spend = -amt if spend_is_negative else amt
        if spend == 0:
            continue

        is_refund = False
        if spend < 0:
            # Credits: only keep refunds (they offset spending); skip salary/transfers-in.
            if any(w in desc.upper() for w in REFUND_WORDS):
                is_refund = True
            else:
                result.skipped_income += 1
                continue

        txn_date = d.date()
        key = (txn_date, spend, clean_description(desc))
        seen[key] += 1
        result.transactions.append(
            ParsedTransaction(
                row=line,
                txn_date=txn_date,
                description=desc[:500],
                merchant=normalize_merchant(desc)[:255],
                amount=spend.quantize(Decimal("0.01")),
                is_refund=is_refund,
                dedupe_hash=make_hash(txn_date, spend, desc, seen[key]),
            )
        )
    return result
