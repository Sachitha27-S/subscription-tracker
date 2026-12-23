from fastapi import APIRouter

from app.api.v1 import alternatives, auth, dashboard, goals, imports, insights, settings, subscriptions, transactions, usage

api_router = APIRouter(prefix="/api/v1")
for module in (auth, dashboard, transactions, imports, subscriptions, insights, alternatives, usage, goals, settings):
    api_router.include_router(module.router)

