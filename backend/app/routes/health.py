from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """No auth and no database call, so it answers fast even after a cold start."""
    return {"status": "ok"}
