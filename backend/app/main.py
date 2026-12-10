from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    access_requests,
    admin,
    analytics,
    auth,
    dashboard,
    directory,
    employees,
    governance,
    knowledge,
    rbac,
    reports,
    tickets,
    workflows,
)
from app.api.health import router as health_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging

settings = get_settings()
setup_logging(debug=settings.debug)

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="IDENTIA AI — Intelligent Identity & Access Management Platform (Simulation)",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)
app.include_router(health_router, prefix=settings.api_v1_prefix)
for _router in (
    auth.router, employees.router, access_requests.router, admin.router, dashboard.router,
    directory.router, tickets.router, knowledge.router, workflows.router,
    rbac.router, governance.router, analytics.router, reports.router,
):
    app.include_router(_router, prefix=settings.api_v1_prefix)
