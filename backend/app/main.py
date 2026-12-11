from fastapi import FastAPI, Request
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
    # Interactive API docs are a development aid; don't publish them elsewhere.
    docs_url="/docs" if settings.is_development else None,
    redoc_url="/redoc" if settings.is_development else None,
    openapi_url="/openapi.json" if settings.is_development else None,
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
API_ONLY_HEADERS = {
    # API responses hold personal data: never cache them, never render them as a page.
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if request.url.path.startswith(settings.api_v1_prefix):
        response.headers.update(API_ONLY_HEADERS)
    return response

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
