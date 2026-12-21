import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1 import api_router
from app.core.config import settings
from app.core.logging import setup_logging
from app.db.database import engine

setup_logging()
log = logging.getLogger("worthly")

app = FastAPI(
    title="Worthly API",
    description="Subscription spending intelligence platform. Authenticate via /api/v1/auth, "
    "then send `Authorization: Bearer <token>`.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.exception_handler(SQLAlchemyError)
async def db_error_handler(request: Request, exc: SQLAlchemyError):
    log.exception("database error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=503, content={"detail": "Database error. Please try again."})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    log.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/", tags=["meta"])
def home():
    return {"app": "Worthly", "status": "running", "docs": "/docs"}


@app.get("/health", tags=["meta"])
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "connected"}
    except Exception:  # noqa: BLE001
        log.exception("health check failed")
        return JSONResponse(status_code=503, content={"status": "unhealthy", "database": "disconnected"})
