from fastapi import APIRouter

from src.config.env import Config
from src.exceptions.errors import Unavailable
from src.utils import redis

router = APIRouter(tags=["Monitoring"])


@router.get("/health")
async def health() -> dict[str, str]:
    """It is running."""
    return {"status": "ok", "version": Config.VERSION}


@router.get("/ready")
async def ready() -> dict[str, str]:
    """Someone can log in."""
    if not await redis.works() or not Config.SSO_URL or not Config.SSO_CLIENT_SECRET:
        raise Unavailable()
    return {"status": "ok"}
