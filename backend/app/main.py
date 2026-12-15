"""Mock API gateway: one FastAPI app, one router per mock cloud service.

Run:  uvicorn app.main:app --port 8000   (from the backend folder)
"""
import threading
import time
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .db import get_db, init_db
from .module1_store import router as store_router
from .module2_backbone import router as backbone_router, process_new_events
from .module3_ml import router as ml_router, ensure_model
from .module4_recovery import router as recovery_router, run_recovery
from .module5_dashboard import router as dashboard_router, service_for, simulate_customer_responses

_stop = threading.Event()


def worker_loop():
    """Event stream consumer (Module 2) followed by the workflow scheduler step (Module 4)."""
    while not _stop.is_set():
        try:
            process_new_events()
            run_recovery()
            simulate_customer_responses()
        except Exception:
            traceback.print_exc()
        _stop.wait(config.WORKER_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    ensure_model()
    t = threading.Thread(target=worker_loop, daemon=True, name="event-stream-worker")
    t.start()
    yield
    _stop.set()


app = FastAPI(title="JourneyGuard AI (mock cloud)", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def request_log(request: Request, call_next):
    """Mock monitoring: log calls to each mock service for the service health panel."""
    start = time.perf_counter()
    response = await call_next(request)
    service = service_for(request.url.path)
    if service and request.method != "OPTIONS":
        ms = (time.perf_counter() - start) * 1000
        with get_db() as db:
            db.execute(
                "INSERT INTO request_log(service, method, path, status, ms, ts) VALUES (?,?,?,?,?,?)",
                (service, request.method, request.url.path, response.status_code, ms, time.time()),
            )
    return response


for r in (store_router, backbone_router, ml_router, recovery_router, dashboard_router):
    app.include_router(r)

# Serve the built React app if it exists (npm run build), so one command runs everything.
DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        return FileResponse(DIST / "index.html")
