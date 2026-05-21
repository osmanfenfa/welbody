import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.admin import router as admin_router
from app.api.appointments import router as appointments_router
from app.api.auth import router as auth_router
from app.api.departments import router as departments_router
from app.api.doctors import router as doctor_router
from app.api.inventory import router as inventory_router
from app.api.laboratory import router as laboratory_router
from app.api.nursing import router as nursing_router
from app.api.pharmacy import router as pharmacy_router
from app.api.triage import router as triage_router
from app.api.users import router as users_router
from app.db.init_db import init_db
import app.models  # noqa: F401

app = FastAPI(title="WELBODY API", version="1.0.0", docs_url="/docs", redoc_url="/redoc")

_allowed_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def startup() -> None:
    try:
        init_db()
        print("Database initialized successfully")
    except Exception as exc:
        print(f"Warning: Could not initialize database: {exc}")
        print("Continuing without database connection...")

app.include_router(admin_router)
app.include_router(appointments_router)
app.include_router(auth_router)
app.include_router(departments_router)
app.include_router(doctor_router)
app.include_router(inventory_router)
app.include_router(laboratory_router)
app.include_router(nursing_router)
app.include_router(pharmacy_router)
app.include_router(triage_router)
app.include_router(users_router)

@app.get("/")
def root():
    return {
        "message": "WELBODY API",
        "module": "System Administrator",
        "status": "online",
    }
