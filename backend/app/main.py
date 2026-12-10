import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.health import router as health_router
from app.core.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("agentcloud")
settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")
app.include_router(health_router, prefix="/api")


@app.exception_handler(Exception)
async def safe_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # Keep exception details and request payloads in server-side logs only.
    logger.error("Unhandled request error", extra={"path": request.url.path, "error_type": type(exc).__name__})
    return JSONResponse(status_code=500, content={"detail": "An unexpected error occurred."})
