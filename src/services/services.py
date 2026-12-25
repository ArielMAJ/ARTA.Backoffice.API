"""
The services that every app uses. Each one says which projects it has, and does what
this one asks as if it were the project.
"""

from enum import StrEnum
from typing import Any

import httpx
from loguru import logger

from src.config.env import Config
from src.exceptions.errors import ApiError, Conflict, NotFound, Unavailable
from src.services import http


class Service(StrEnum):
    CREDITS = "credits"
    FLAGS = "flags"


def _settings(service: Service) -> tuple[str, str, str]:
    if service is Service.CREDITS:
        return (
            Config.CREDITS_URL,
            Config.CREDITS_ADMIN_KEY,
            Config.CREDITS_BYPASS_SECRET,
        )
    return Config.FLAGS_URL, Config.FLAGS_ADMIN_KEY, Config.FLAGS_BYPASS_SECRET


async def ask(
    service: Service,
    method: str,
    path: str,
    *,
    project: str = "",
    json: Any = None,
    params: dict[str, Any] | None = None,
) -> Any:
    url, key, secret = _settings(service)
    down = Unavailable(code="SERVICE_UNAVAILABLE", service=service)
    if not url:
        raise down
    try:
        response = await http.client.request(
            method,
            url + path,
            json=json,
            params=params,
            headers={
                "API-KEY": key,
                **({"X-PROJECT": project} if project else {}),
                **http.bypass(secret),
            },
        )
    except httpx.HTTPError as error:
        logger.error(f"{service} failed: {type(error).__name__}")
        raise down from None
    if response.is_success:
        return response.json() if response.content else None
    match response.status_code:
        case 404:
            raise NotFound()
        case 409:
            raise Conflict()
        case 422:
            raise ApiError("Check the fields.", code="WRONG_INPUT", status=422)
    logger.error(f"{service} answered {response.status_code} to {method}")
    raise down
