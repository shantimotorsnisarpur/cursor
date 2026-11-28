from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import FRONTEND_DIR
from backend.routers import accounts, auth_router, dashboard, parts, reports, showroom, workshop

app = FastAPI(
    title="AutoWheel Cloud Web",
    description="Cloud-ready web portal mirroring AutoWheel (StoneMagic) for Shanti Motors",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(dashboard.router)
app.include_router(showroom.router)
app.include_router(workshop.router)
app.include_router(parts.router)
app.include_router(accounts.router)
app.include_router(reports.router)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    index_path = FRONTEND_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return {"message": "AutoWheel API running. Frontend not found."}
