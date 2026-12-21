"""Public lightweight health probe."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Return minimal liveness response without exposing internal details."""
    return {"status": "ok"}
