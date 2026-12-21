"""Pure unit tests (no database): CSV parsing, merchant normalisation, recurring detection."""
from datetime import date

from app.services.csv_import import parse_amount, parse_transactions, read_csv
from app.services.merchants import normalize_merchant
from app.services.recurring import detect_recurring
from tests.sample_statement import build_statement_csv


def _parse(csv_text: str, **kw):
    return parse_transactions(read_csv(csv_text.encode()), **kw)


def test_amount_parsing_variants():
    assert str(parse_amount("₹1,234.50")) == "1234.50"
    assert str(parse_amount("(45.00)")) == "-45.00"
    assert str(parse_amount("1.234,50")) == "1234.50"
    assert str(parse_amount("12.00 DR")) == "-12.00"
    assert parse_amount("abc") is None and parse_amount("") is None


def test_merchant_normalisation():
    assert normalize_merchant("NETFLIX.COM 866-579-7172") == "Netflix"
    assert normalize_merchant("GOOGLE *YOUTUBE PREMIUM g.co/helppay") == "YouTube Premium"
    assert normalize_merchant("POS 4411 SWIGGY ORDER 8831") == normalize_merchant("SWIGGY ORDER 12345")


def test_parse_handles_refunds_income_and_bad_rows():
    csv = "Date,Description,Amount\n01/03/2026,NETFLIX.COM,-649.00\n02/03/2026,SALARY,50000\n" \
          "03/03/2026,REFUND AMAZON,500\nnot-a-date,BAD,-1\n04/03/2026,COFFEE,notanumber\n"
    r = _parse(csv)
    assert r.amount_convention == "negative_is_spend"
    assert len(r.transactions) == 2  # netflix + refund
    assert [t.is_refund for t in r.transactions] == [False, True]
    assert r.skipped_income == 1
    assert len(r.errors) == 2


def test_debit_credit_columns_and_positive_convention():
    csv = "Txn Date,Narration,Withdrawal Amt,Deposit Amt\n2026-03-01,NETFLIX,649.00,\n2026-03-02,SALARY,,9000\n"
    r = _parse(csv)
    assert r.mapping["debit"] == "Withdrawal Amt" and len(r.transactions) == 1
    r2 = _parse("Date,Details,Amount\n2026-03-01,SPOTIFY,119\n2026-04-01,SPOTIFY,119\n")  # credit-card style: positive = spend
    assert r2.amount_convention == "positive_is_spend" and len(r2.transactions) == 2


def test_identical_rows_in_one_file_kept_but_reimport_hashes_are_stable():
    csv = "Date,Description,Amount\n01/03/2026,TEA,-10\n01/03/2026,TEA,-10\n"
    a, b = _parse(csv), _parse(csv)
    assert len(a.transactions) == 2
    assert a.transactions[0].dedupe_hash != a.transactions[1].dedupe_hash
    assert [t.dedupe_hash for t in a.transactions] == [t.dedupe_hash for t in b.transactions]


def test_missing_columns_raises_helpful_error():
    import pytest
    from app.services.csv_import import CsvError

    with pytest.raises(CsvError):
        _parse("foo,bar\n1,2\n")


def _candidates():
    res = _parse(build_statement_csv())
    rows = [{"id": i, "merchant": t.merchant, "txn_date": t.txn_date, "amount": t.amount, "is_refund": t.is_refund}
            for i, t in enumerate(res.transactions)]
    return {c.merchant: c for c in detect_recurring(rows, today=date.today())}


def test_detects_real_subscriptions():
    found = _candidates()
    for name in ("Netflix", "Spotify", "YouTube Premium", "Apple Services", "Gym Membership"):
        assert name in found, f"{name} should be detected, got {list(found)}"
    assert found["Spotify"].billing_cycle == "monthly" and found["Spotify"].confidence >= 0.8
    assert found["Amazon Prime"].billing_cycle == "yearly"


def test_does_not_flag_habits_as_subscriptions():
    found = _candidates()
    for name in ("Swiggy Order", "Swiggy", "Zomato", "Bigbasket Grocery", "Uber Trip Help", "Starbucks Coffee"):
        assert name not in found, f"{name} is a habit, not a subscription"


def test_price_increase_detected_with_explanation():
    nf = _candidates()["Netflix"]
    assert nf.previous_amount is not None and nf.amount > nf.previous_amount
    assert nf.reasons and set(nf.breakdown) == {"interval_regularity", "amount_stability", "history_depth", "merchant_prior"}
