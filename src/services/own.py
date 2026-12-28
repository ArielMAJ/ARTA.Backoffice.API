"""
What only one app has, such as its companies. It is asked to the app itself, with a key
that is only for this server. Another app with the same needs is one more line here.
"""

from typing import Any

from src.config.env import Config
from src.exceptions.errors import NotFound
from src.services.services import request


def _settings(app: str) -> tuple[str, str, str]:
    if app == Config.GESTAO_ID and Config.GESTAO_ADMIN_KEY:
        return (
            Config.GESTAO_URL,
            Config.GESTAO_ADMIN_KEY,
            Config.GESTAO_BYPASS_SECRET,
        )
    raise NotFound()


def apps() -> list[str]:
    return [Config.GESTAO_ID] if Config.GESTAO_ADMIN_KEY else []


async def ask(app: str, by: str, method: str, path: str, **more: Any) -> Any:
    """`by` is who is here, for what the app writes about its changes."""
    return await request(
        app, _settings(app), method, f"/admin{path}", {"X-BY": by}, **more
    )
