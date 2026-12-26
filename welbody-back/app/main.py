import time
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.logging import configure_logging, get_logger

configure_logging(settings.LOG_LEVEL)

import app.models  # noqa: E402,F401  (register all models)
from app.api.admin import router as admin_router  # noqa: E402
from app.api.analytics import router as analytics_router  # noqa: E402
from app.api.assignments import router as assignments_router  # noqa: E402
from app.api.badges import router as badges_router  # noqa: E402
from app.api.directory import router as directory_router  # noqa: E402
from app.api.feedback import router as feedback_router  # noqa: E402
from app.api.lab_catalog import router as lab_catalog_router  # noqa: E402
from app.api.appointments import router as appointments_router  # noqa: E402
from app.api.auth import router as auth_router  # noqa: E402
from app.api.departments import router as departments_router  # noqa: E402
from app.api.doctors import router as doctor_router  # noqa: E402
from app.api.inventory import router as inventory_router  # noqa: E402
from app.api.laboratory import router as laboratory_router  # noqa: E402
from app.api.nursing import router as nursing_router  # noqa: E402
from app.api.pharmacy import router as pharmacy_router  # noqa: E402
from app.api.triage import router as triage_router  # noqa: E402
from app.db.init_db import check_database  # noqa: E402
from app.db.session import AuditSessionLocal  # noqa: E402
from app.db.tenant import set_tenant  # noqa: E402
from app.api.fhir import router as fhir_router  # noqa: E402
from app.api.security import router as security_router  # noqa: E402
from app.api.records import admin_router as admin_patients_router, router as records_router  # noqa: E402
from app.api.ops_services import router as ops_services_router  # noqa: E402
from app.api.ops_staff import router as ops_staff_router  # noqa: E402
from app.api.ops_tasks import router as ops_tasks_router  # noqa: E402
from app.api.platform import router as platform_router  # noqa: E402
from app.api.training import router as training_router  # noqa: E402
from app.api.ops_wards import router as ops_wards_router  # noqa: E402
from app.services import monitor_service  # noqa: E402
from app.services.email_templates import LOGO_PATH  # noqa: E402
from app.services.audit_service import AuditService  # noqa: E402

logger = get_logger("welbody")

# Requests to these paths read or change patient health information and are
# written to the audit log (who, what, when, from where, outcome).
PHI_PATH_PREFIXES = (
    "/triage/", "/doctor/", "/nursing/", "/lab-technician/",
    "/pharmacy/patients/", "/pharmacy/prescriptions", "/appointments",
    "/care-assignments", "/directory/patients", "/fhir/", "/records/patients/", "/records/documents/",
    "/admin/patients", "/wards", "/handover", "/tasks", "/free-care/patients", "/free-care/claims",
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    # The API returns data, never pages: nothing in a response may run, load or be framed.
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-site",
    # Responses contain patient data: never store them in browser or proxy caches.
    "Cache-Control": "no-store",
}
# The interactive docs load their scripts and styles from a CDN.
DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


@asynccontextmanager
async def lifespan(_: FastAPI):
    check_database()
    logger.info("api started", extra={"environment": settings.ENVIRONMENT})
    yield


app = FastAPI(
    title="WELBODY API",
    version="1.1.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.ENABLE_DOCS else None,
    redoc_url="/redoc" if settings.ENABLE_DOCS else None,
    openapi_url="/openapi.json" if settings.ENABLE_DOCS else None,
)


def _write_phi_audit(request: Request, status_code: int) -> None:
    user = getattr(request.state, "user", None)
    if not user:
        return
    db = AuditSessionLocal()
    try:
        set_tenant(db, user.get("hospital_id"))
        AuditService.log_event(
            db=db,
            event_type="PHI_ACCESS" if request.method == "GET" else "PHI_CHANGE",
            hospital_id=user.get("hospital_id"),
            user_id=user.get("user_id"),
            username=user.get("username"),
            endpoint=request.url.path[:255],
            method=request.method,
            status_code=status_code,
            ip_address=request.client.host if request.client else None,
            patient_id=(request.path_params or {}).get("patient_id"),
        )
    finally:
        db.close()


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid4().hex
    request.state.request_id = request_id
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        # Never leak internals (stack traces, SQL, exception text) to the client.
        logger.exception("unhandled error", extra={"request_id": request_id, "path": request.url.path})
        response = JSONResponse(status_code=500, content={"detail": "Internal server error", "request_id": request_id})

    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    user = getattr(request.state, "user", None) or {}
    logger.info(
        "request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
            "user_id": user.get("user_id"),
            "hospital_id": user.get("hospital_id"),
        },
    )

    if request.url.path.startswith(PHI_PATH_PREFIXES):
        await run_in_threadpool(_write_phi_audit, request, response.status_code)
    if response.status_code >= 500:
        await run_in_threadpool(monitor_service.server_error, request.url.path)

    response.headers["X-Request-ID"] = request_id
    is_docs = request.url.path.startswith(DOCS_PATHS)
    for name, value in SECURITY_HEADERS.items():
        if is_docs and name in ("Content-Security-Policy", "Cross-Origin-Resource-Policy"):
            continue
        response.headers.setdefault(name, value)
    if settings.ENVIRONMENT == "production" or settings.COOKIE_SECURE:
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    return response


# Added last so it is the outermost layer: error responses still carry CORS headers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
    expose_headers=["X-Request-ID", "Content-Disposition", "Retry-After"],
)

for router in (
    auth_router, admin_router, appointments_router, departments_router, doctor_router,
    inventory_router, laboratory_router, nursing_router, pharmacy_router, triage_router,
    analytics_router, assignments_router, badges_router, directory_router, feedback_router, lab_catalog_router,
    fhir_router, security_router, records_router, admin_patients_router,
    ops_staff_router, ops_wards_router, ops_tasks_router, ops_services_router, training_router,
    platform_router,
):
    app.include_router(router)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


@app.api_route(LOGO_PATH, methods=["GET", "HEAD"], include_in_schema=False)
def email_logo():
    """The logo shown in emails: public, and allowed inside a webmail page."""
    return FileResponse(Path(__file__).parent / "assets" / "email-logo.png", media_type="image/png", headers={
        "Cache-Control": "public, max-age=604800", "Cross-Origin-Resource-Policy": "cross-origin"})


@app.get("/", tags=["meta"])
def root():
    return {"message": "WELBODY API", "status": "online"}
