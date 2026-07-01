import os, sys
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, os.path.dirname(__file__))
import db
import zone_data

app = FastAPI(title="GPSC Underground Cable API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_WEB = Path(__file__).parent.parent / "web"

if (_WEB / "static").is_dir():
    app.mount("/static", StaticFiles(directory=str(_WEB / "static")), name="static")
if (_WEB / "pages").is_dir():
    app.mount("/pages", StaticFiles(directory=str(_WEB / "pages")), name="pages")


@app.get("/")
def root():
    return RedirectResponse("/pages/index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "db": db.is_connected()}
