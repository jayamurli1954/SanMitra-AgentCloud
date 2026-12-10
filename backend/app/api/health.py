from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness check")
def health() -> dict[str, str]:
    """Return process liveness only; this does not assert database or tenant readiness."""
    return {"status": "ok"}
