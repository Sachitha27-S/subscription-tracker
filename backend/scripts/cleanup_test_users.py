"""Delete throw-away accounts created by automated tests (emails ending @worthly-test.example).

Child rows are removed by ON DELETE CASCADE. Real user accounts are never touched.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import delete, func, select  # noqa: E402

from app.db.database import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402

with SessionLocal() as db:
    n = db.scalar(select(func.count()).select_from(User).where(User.email.like("%@worthly-test.example")))
    db.execute(delete(User).where(User.email.like("%@worthly-test.example")))
    db.commit()
    print(f"removed {n} test accounts; {db.scalar(select(func.count()).select_from(User))} real accounts remain")
