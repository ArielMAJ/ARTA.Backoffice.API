"""Who can ask for something. Every request goes through here."""

import time
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Response

from src.config.env import Config
from src.exceptions.errors import Forbidden, NotLoggedIn
from src.services import session
from src.utils.rate_limits import consume

IS_SECURE = Config.PUBLIC_URL.startswith("https://")
# With this prefix, browsers only accept it from this address, and with TLS
_PREFIX = "__Host-" if IS_SECURE else ""
PROVED_SECONDS = 15 * 60
"""How long the password written in the ARTA account counts for what matters most"""
SESSION, BROWSER = f"{_PREFIX}session", f"{_PREFIX}begun"


@dataclass(frozen=True)
class Admin:
    id: str
    name: str
    proved_at: int = 0

    @property
    def by(self) -> str:
        """What the services write about who changed something. Never the name"""
        return f"arta:{self.id}"


def set_cookie(response: Response, name: str, value: str, seconds: int) -> None:
    response.set_cookie(
        name,
        value,
        max_age=seconds,
        path="/",
        secure=IS_SECURE,
        httponly=True,
        # The person comes back from the ARTA account by a link, so it can't be strict
        samesite="lax",
    )


def delete_cookie(response: Response, name: str) -> None:
    response.delete_cookie(
        name, path="/", secure=IS_SECURE, httponly=True, samesite="lax"
    )


async def current_admin(request: Request) -> Admin:
    try:
        found = await session.check(request.cookies.get(SESSION, ""))
    except session.Replaced:
        raise NotLoggedIn(code="REPLACED") from None
    # Asked every time, so that who is taken out of the list leaves at once
    if not found or found.id not in Config.ADMIN_IDS:
        raise NotLoggedIn()
    if request.method != "GET":
        # The cookie also goes in the requests that another site makes
        if request.headers.get("origin") != Config.APP_URL:
            raise Forbidden()
        await consume("change", found.id)
    return Admin(found.id, found.name, found.proved_at)


CurrentAdmin = Annotated[Admin, Depends(current_admin)]


async def proved_admin(admin: CurrentAdmin) -> Admin:
    """
    For the logins and the keys, which open everything else. Who only has this browser
    for a moment, or a stolen cookie, can't change them.
    """
    if time.time() - admin.proved_at > PROVED_SECONDS:
        raise Forbidden(code="PASSWORD_AGAIN")
    return admin


ProvedAdmin = Annotated[Admin, Depends(proved_admin)]
