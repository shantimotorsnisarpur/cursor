from __future__ import annotations

from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import BASE_DIR, FRONTEND_DIR
from backend.routers import accounts, auth_router, dashboard, parts, reports, showroom, workshop

PUBLIC_DIR = BASE_DIR / "public"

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

if PUBLIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(PUBLIC_DIR)), name="static")
elif FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path.startswith("api/") or full_path == "api":
        raise HTTPException(status_code=404, detail=f"API endpoint not found: /{full_path}")
    for candidate in [PUBLIC_DIR / full_path, FRONTEND_DIR / full_path]:
        if full_path and candidate.is_file():
            return FileResponse(candidate)
    for candidate_index in [PUBLIC_DIR / "index.html", FRONTEND_DIR / "index.html"]:
        if candidate_index.is_file():
            return FileResponse(candidate_index)
    return {"message": "AutoWheel API running."}
