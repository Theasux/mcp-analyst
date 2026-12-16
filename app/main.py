from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.chat import router as chat_router
from app.api.meta import router as meta_router
from app.api.sessions import router as sessions_router
from app.config import Settings, get_settings
from app.container import build_services


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        services = build_services(settings or get_settings())
        async with services.toolkit:
            app.state.services = services
            tools = await services.toolkit.list_tools()
            logger.info(
                "MCP Analyst started mode=%s llm=%s tools=%s",
                services.settings.mcp_mode,
                services.settings.llm_configured,
                [tool.name for tool in tools],
            )
            yield
        logger.info("MCP Analyst stopped")

    application = FastAPI(
        title="MCP Analyst API",
        description="An auditable MCP-powered data analysis agent",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.include_router(chat_router)
    application.include_router(sessions_router)
    application.include_router(meta_router)

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @application.get("/", include_in_schema=False)
    def index():
        index_file = STATIC_DIR / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        return {"message": "MCP Analyst API is running. Open /docs."}

    return application


app = create_app()
