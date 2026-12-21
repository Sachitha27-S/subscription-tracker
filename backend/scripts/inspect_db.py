"""List tables, columns and row counts in the connected database (read-only)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import settings  # noqa: E402
from sqlalchemy import create_engine, inspect, text  # noqa: E402

engine = create_engine(settings.sqlalchemy_url)
insp = inspect(engine)
with engine.connect() as c:
    for t in insp.get_table_names():
        n = c.execute(text(f'select count(*) from "{t}"')).scalar()
        print(f"{t} ({n} rows): " + ", ".join(col["name"] for col in insp.get_columns(t)))
    print("alembic_version" in insp.get_table_names() and "alembic present" or "no alembic")
