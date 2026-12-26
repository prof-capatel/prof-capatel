from contextlib import asynccontextmanager
import logging
import os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.config import DATA_DIR, FACES_DIR, SNAPSHOTS_DIR
from src.core.face_engine import face_engine
from src.database.session import init_db
from src.server.routes import (
    views_public,
    views_auth,
    views_employee,
    views_dashboard,
    api_auth,
    api_super_admin,
    api_academic,
    api_teacher,
    api_tenants,
    api_nodes,
    api_enrollment,
    api_attendance,
    api_branding,
    api_payroll,
    api_leave,
    api_employee_portal,
    api_shifts,
    api_demo,
    api_tasks,
)

# Configure root logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("attendance_app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initializes MySQL database schema and preloads partitioned FaceEngine cache into RAM."""
    logger.info("Initializing Multi-Tenant MySQL Attendance SaaS...")
    # 1. Initialize DB schema
    init_db()
    logger.info("MySQL database schema and default tenant initialized.")

    # 2. Preload face embeddings into in-memory matrix partitioned by tenant
    try:
        face_engine.initialize()
    except Exception as e:
        logger.warning(f"FaceEngine initialization notice: {e}")

    logger.info("Server startup complete. Ready for multi-tenant node streams.")
    yield
    logger.info("Server shutting down.")


# Create FastAPI application
app = FastAPI(
    title="Multi-Tenant Thin-Client Face Recognition Attendance SaaS",
    description="Central recognition server for classroom edge capture nodes across multiple institutions.",
    version="2.0.0",
    lifespan=lifespan,
)

# Enable CORS for cross-origin or local network edge devices
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Website Access & SEO Traffic Logging Middleware
@app.middleware("http")
async def track_access_logs(request, call_next):
    import time
    from src.server.services import traffic_analytics
    
    start_time = time.time()
    response = await call_next(request)
    duration_ms = (time.time() - start_time) * 1000

    try:
        client_ip = request.client.host if request.client else "127.0.0.1"
        user_agent = request.headers.get("user-agent", "")
        referer = request.headers.get("referer", "")
        path = request.url.path
        method = request.method
        status_code = response.status_code

        traffic_analytics.record_request(
            method=method,
            path=path,
            client_ip=client_ip,
            user_agent=user_agent,
            referer=referer,
            status_code=status_code,
            duration_ms=duration_ms,
        )
    except Exception:
        pass

    return response


# Technical SEO: Enforce X-Robots-Tag noindex, nofollow on private, auth, and application routes
PRIVATE_NOINDEX_PREFIXES = (
    "/saas",
    "/login",
    "/demo-login",
    "/demo",
    "/super-admin",
    "/dashboard",
    "/live-capture",
    "/employees",
    "/students",
    "/payroll",
    "/settings",
    "/academic-management",
    "/api/",
    "/onboard/",
    "/check-in/",
    "/portal/",
    "/employee/",
    "/mobile",
    "/clients",
    "/tasks",
)

@app.middleware("http")
async def apply_noindex_headers(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if any(path == prefix or path.startswith(prefix + "/") or (prefix.endswith("/") and path.startswith(prefix)) for prefix in PRIVATE_NOINDEX_PREFIXES):
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response

# Mount Static Assets & Data Storage
app.mount("/static", StaticFiles(directory="src/server/static"), name="static")
app.mount("/data", StaticFiles(directory=str(DATA_DIR)), name="data")
if os.path.exists("screenshots"):
    app.mount("/screenshots", StaticFiles(directory="screenshots"), name="screenshots")
FLUTTER_WEB_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "flutter_web_app", "build", "web")
if os.path.exists(FLUTTER_WEB_DIR):
    app.mount("/mobile", StaticFiles(directory=FLUTTER_WEB_DIR, html=True), name="mobile_app")

# Register Routers
app.include_router(views_dashboard.router)
app.include_router(api_auth.router)
app.include_router(api_super_admin.router)
app.include_router(api_academic.router)
app.include_router(api_teacher.router)
app.include_router(api_tenants.router)
app.include_router(api_nodes.router)
app.include_router(api_enrollment.router)
app.include_router(api_attendance.router)
app.include_router(api_branding.router)
app.include_router(api_payroll.router)
app.include_router(api_leave.router)
app.include_router(api_employee_portal.router)
app.include_router(api_shifts.router)
app.include_router(api_demo.router)
app.include_router(api_demo.contact_router)
app.include_router(api_tasks.router)


@app.get("/health")
def health_check():
    """Health check endpoint for node discovery."""
    return {"status": "healthy", "service": "Multi-Tenant Face Recognition Attendance SaaS"}


@app.get("/download/mobile-app")
def download_mobile_app():
    """Directly download the compiled Android APK for the employee attendance mobile app."""
    candidates = [
        os.path.join(os.path.dirname(__file__), "..", "..", "flutter_web_app", "build", "app", "outputs", "flutter-apk", "app-release.apk"),
        os.path.join(os.path.dirname(__file__), "static", "attendance-app.apk"),
    ]
    for apk_path in candidates:
        if os.path.exists(apk_path):
            return FileResponse(
                apk_path,
                media_type="application/vnd.android.package-archive",
                filename="CuriosityAttendance.apk"
            )
    raise HTTPException(status_code=404, detail="Mobile app APK is currently building or not yet published.")

