"""
Whose the ids are. ARTA.Credits only has ids, and only ARTA.SSO has the emails, so they
are put together here and kept nowhere.
"""

from collections.abc import Sequence
from typing import Any

from src.config.env import Config
from src.exceptions.errors import ApiError, NotFound
from src.services.services import Service, ask

HIGHEST_ID = 2**31 - 1
MOST_IDS = 100

Account = dict[str, Any]


def _ids(people: Sequence[str | None]) -> list[int]:
    """An account has a number. Anything else is of something that isn't an account."""
    numbers = {int(one) for one in people if one and one.isascii() and one.isdecimal()}
    return sorted(one for one in numbers if 1 <= one <= HIGHEST_ID)[:MOST_IDS]


async def find(
    app: str, email: str = "", people: Sequence[str | None] = ()
) -> list[Account]:
    ids = _ids(people)
    if not Config.LOGINS_ADMIN_KEY or not (ids or email):
        return []
    body = {"ids": ids, "email": email}
    path = f"/projects/{app}/accounts/search"
    try:
        return await ask(Service.LOGINS, "POST", path, json=body)
    except NotFound:
        # An app without logins there, or an ARTA.SSO that doesn't know this yet
        return []


async def find_if_possible(
    app: str, email: str = "", people: Sequence[str | None] = ()
) -> list[Account]:
    """The credits are shown anyway, only with the ids."""
    try:
        return await find(app, email, people)
    except ApiError:
        return []
