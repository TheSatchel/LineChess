import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.http_route import router as http_router
from backend.websocket_handler import Lobby
from backend.ws_routes import router as ws_router
from config import BASE_DIR


@asynccontextmanager
async def lifespan(app: FastAPI):
    lobby = Lobby()
    app.state.lobby = lobby
    cleaner = asyncio.create_task(lobby.clean_idle())
    try:
        yield
    finally:
        cleaner.cancel()
        with suppress(asyncio.CancelledError):
            await cleaner


app = FastAPI(title="线棋棋室", lifespan=lifespan)
app.include_router(http_router)
app.include_router(ws_router)
web_root = BASE_DIR / "quart_app"
app.mount("/static", StaticFiles(directory=web_root / "static"), name="static")


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(web_root / "templates" / "index.html", media_type="text/html")
