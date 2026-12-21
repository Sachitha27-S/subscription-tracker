"""Builds a realistic *synthetic* bank statement CSV (for tests and demo imports)."""
import random
from datetime import date, timedelta


def build_statement_csv(today: date | None = None, months: int = 8, seed: int = 7) -> str:
    rnd = random.Random(seed)
    today = today or date.today()
    start = today - timedelta(days=30 * months)
    rows: list[tuple[date, str, float]] = []  # (date, description, signed amount: negative = money out)

    def monthly(desc: str, amount_fn, day: int):
        d = start.replace(day=1)
        while d <= today:
            try:
                when = d.replace(day=day)
            except ValueError:
                when = d.replace(day=28)
            if start <= when <= today:
                rows.append((when, desc, -amount_fn(when)))
            d = (d.replace(day=28) + timedelta(days=4)).replace(day=1)

    monthly("NETFLIX.COM 866-579-7172", lambda w: 649.0 if w < today - timedelta(days=65) else 799.0, 5)
    monthly("SPOTIFY P1A2B3C4D5", lambda w: 119.0, 12)
    monthly("GOOGLE *YOUTUBE PREMIUM g.co/helppay", lambda w: 149.0, 18)
    monthly("PLANET FITNESS GYM MEMBERSHIP", lambda w: 999.0, 2)
    monthly("ICLOUD.COM/BILL APPLE.COM/BILL", lambda w: 75.0, 22)
    monthly("ACME SALARY CREDIT", lambda w: -85000.0, 1)  # income (negative spend)
    # Non-subscription habits: irregular dates and amounts
    for _ in range(45):
        d = start + timedelta(days=rnd.randint(0, (today - start).days))
        rows.append((d, rnd.choice(["SWIGGY ORDER 8831", "ZOMATO 77123", "BIGBASKET GROCERY", "UBER TRIP HELP.UBER.COM"]),
                     -round(rnd.uniform(120, 1800), 2)))
    # Weekly-ish but variable coffee should NOT be flagged (amounts vary a lot)
    for i in range(10):
        rows.append((today - timedelta(days=7 * i + rnd.randint(0, 2)), "STARBUCKS COFFEE", -round(rnd.uniform(150, 650), 2)))
    # Annual subscription
    rows.append((today - timedelta(days=370), "AMAZON PRIME MEMBERSHIP", -1499.0))
    rows.append((today - timedelta(days=5), "AMAZON PRIME MEMBERSHIP", -1499.0))
    # A refund and a one-off anomaly-sized purchase
    rows.append((today - timedelta(days=20), "REFUND FLIPKART ORDER 2231", 899.0))
    rows.append((today - timedelta(days=9), "SWIGGY ORDER 9999", -14500.0))

    rows.sort()
    lines = ["Date,Description,Amount,Balance"]
    for d, desc, amt in rows:
        lines.append(f'{d.strftime("%d/%m/%Y")},"{desc}",{amt:.2f},0')
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import sys

    sys.stdout.write(build_statement_csv())
