"""
The services that every app uses. Each one says which projects it has, and does what
this one asks as if it were the project.
"""

import re
from enum import StrEnum
from typing import Any

import httpx
from loguru import logger

from src.config.env import Config
from src.exceptions.errors import ApiError, Conflict, NotFound, TooMany, Unavailable
from src.services import http


class Service(StrEnum):
    CREDITS = "credits"
    FLAGS = "flags"
    LOGINS = "logins"
    BILLING = "billing"


def _settings(service: Service) -> tuple[str, str, str]:
    if service is Service.CREDITS:
        return (
            Config.CREDITS_URL,
            Config.CREDITS_ADMIN_KEY,
            Config.CREDITS_BYPASS_SECRET,
        )
    if service is Service.LOGINS:
        return Config.LOGINS_URL, Config.LOGINS_ADMIN_KEY, Config.LOGINS_BYPASS_SECRET
    if service is Service.BILLING:
        return (
            Config.BILLING_URL,
            Config.BILLING_ADMIN_KEY,
            Config.BILLING_BYPASS_SECRET,
        )
    return Config.FLAGS_URL, Config.FLAGS_ADMIN_KEY, Config.FLAGS_BYPASS_SECRET


def in_use() -> list[Service]:
    """The ones that came after only appear once their settings are there."""
    keys = {
        Service.LOGINS: Config.LOGINS_ADMIN_KEY,
        Service.BILLING: Config.BILLING_ADMIN_KEY,
    }
    return [one for one in Service if keys.get(one, "always")]


# What ARTA.SSO says that is wrong, which the app explains
_WRONG = {
    "id": "WRONG_ID",
    "name": "WRONG_NAME",
    "url": "WRONG_ADDRESS",
    "methods": "WRONG_LOGINS",
    "redirects": "WRONG_RETURN",
    "login_url": "WRONG_START",
    "keys": "TOO_MANY_KEYS",
    "last_key": "LAST_KEY",
    "emails": "WRONG_EMAILS",
    "limits": "WRONG_LIMITS",
    "account_name": "WRONG_PERSON_NAME",
    "account_email": "WRONG_EMAIL",
    "email_in_use": "EMAIL_IN_USE",
    "no_link": "NO_LINK",
    "visitor": "VISITS_OFF",
    "visits_off": "VISITS_OFF",
    "blocked": "BLOCKED",
}


# And ARTA.Billing, with the same names
_OF_BILLING = {
    "ALREADY_OVER",
    "CHANGED_MEANWHILE",
    "NO_PLANS",
    "ONE_FREE_PLAN",
    "REPEATED_ID",
}


def _reason(response: httpx.Response) -> str | None:
    try:
        said = response.json()
        if "error" in said:
            code = said["error"]["code"]
            return code if code in _OF_BILLING else None
        return _WRONG.get(said["detail"][0]["type"])
    except (ValueError, KeyError, IndexError, TypeError):
        return None


_PATH = re.compile(r"(?:/[A-Za-z0-9_:@-][A-Za-z0-9_.:@-]{0,99}){1,8}")


async def ask(
    service: Service,
    method: str,
    path: str,
    *,
    project: str = "",
    json: Any = None,
    params: dict[str, Any] | None = None,
) -> Any:
    headers = {"X-PROJECT": project} if project else {}
    return await request(
        service, _settings(service), method, path, headers, json=json, params=params
    )


async def request(
    service: str,
    settings: tuple[str, str, str],
    method: str,
    path: str,
    headers: dict[str, str],
    **more: Any,
) -> Any:
    # The entrypoints already check each part. Here, nothing leaves the service
    if not _PATH.fullmatch(path):
        raise NotFound()
    url, key, secret = settings
    down = Unavailable(code="SERVICE_UNAVAILABLE", service=service)
    if not url:
        raise down
    try:
        response = await http.client.request(
            method,
            url + path,
            headers={"API-KEY": key, **headers, **http.bypass(secret)},
            **more,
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
            raise Conflict(code=_reason(response))
        case 422:
            code = _reason(response) or "WRONG_INPUT"
            raise ApiError("Check the fields.", code=code, status=422)
        case 429:
            wait = response.headers.get("Retry-After", "")
            raise TooMany(int(wait) if wait.isdecimal() else 60)
    logger.error(f"{service} answered {response.status_code} to {method}")
    raise down
