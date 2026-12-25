"""
The logins and the counts of requests. It is shared with other services, so every name
begins with this one, and has no email, address or secret that someone could read.
"""

from collections.abc import Awaitable, Callable
from hashlib import sha256
from typing import Any

from loguru import logger
from redis.asyncio import Redis
from redis.exceptions import RedisError

from src.config.env import Config
from src.exceptions.errors import Unavailable

client: Redis | None = (
    Redis.from_url(
        Config.REDIS_URL,
        decode_responses=True,
        socket_timeout=3,
        socket_connect_timeout=3,
    )
    if Config.REDIS_URL
    else None
)


def place(kind: str, secret: str) -> str:
    return f"backoffice:{kind}:{sha256(secret.encode()).hexdigest()}"


async def ask(action: Callable[[Any], Awaitable[Any]]) -> Any:
    """Without an answer nobody gets in."""
    if client:
        try:
            return await action(client)
        except (RedisError, OSError) as error:
            logger.error(f"Redis failed: {type(error).__name__}")
    raise Unavailable()


async def works() -> bool:
    try:
        return bool(await ask(lambda redis: redis.ping()))
    except Unavailable:
        return False
