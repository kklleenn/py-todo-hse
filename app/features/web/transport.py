from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

PUBLIC = Path(__file__).resolve().parents[3] / "public"
router = APIRouter(include_in_schema=False)


@router.get("/")
async def index():
    return FileResponse(PUBLIC / "index.html")


@router.get("/assets/style.css")
async def styles():
    return FileResponse(PUBLIC / "style.css")


@router.get("/assets/app.js")
async def javascript():
    return FileResponse(PUBLIC / "app.js")
