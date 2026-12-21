"""Diagnose the DATABASE_URL in backend/.env without printing the password.

Run from backend/:  venv\\Scripts\\python.exe scripts\\check_db.py
"""
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import normalize_database_url  # noqa: E402
from dotenv import dotenv_values  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

raw = dotenv_values(Path(__file__).resolve().parents[1] / ".env").get("DATABASE_URL", "")
url = normalize_database_url(raw)
print(f"driver={url.drivername} user={url.username} host={url.host} port={url.port} db={url.database}")
print(f"password length={len(url.password or '')}, wrapped in [ ]={str(url.password or '').startswith('[')}")

for fam, label in ((socket.AF_INET, "IPv4"), (socket.AF_INET6, "IPv6")):
    try:
        socket.getaddrinfo(url.host, url.port, fam)
        print(f"{label} DNS record: yes")
    except socket.gaierror:
        print(f"{label} DNS record: no")

try:
    engine = create_engine(url, connect_args={"connect_timeout": 10})
    with engine.connect() as conn:
        print("CONNECTED:", conn.execute(text("select version()")).scalar()[:60])
except Exception as exc:  # noqa: BLE001
    msg = str(exc).strip().splitlines()[0][:300]
    print("CONNECTION FAILED:", type(exc).__name__, msg)
