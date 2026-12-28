"""
The accounts are of ARTA.SSO, and the companies of each one are of its app. The ARTA
accounts, which open this backoffice, aren't of any app and never appear here.
"""

from typing import Any

from src.exceptions.errors import ApiError
from src.services import own
from src.services.access import Admin
from src.services.services import Service, ask


async def whole(app: str, person: int, by: str) -> dict[str, Any]:
    account = await ask(Service.LOGINS, "GET", f"/projects/{app}/accounts/{person}")
    companies = None
    if app in own.apps():
        try:
            path = f"/people/{person}/companies"
            companies = await own.ask(app, by, "GET", path)
        except ApiError:
            # The account can still be seen and changed
            return {**account, "companies": None, "is_missing_companies": True}
    return {**account, "companies": companies, "is_missing_companies": False}


async def act(
    admin: Admin,
    method: str,
    app: str,
    person: int,
    what: str,
    given: dict[str, Any] | None = None,
) -> Any:
    path = f"/projects/{app}/accounts/{person}{what}"
    return await ask(
        Service.LOGINS, method, path, json={**(given or {}), "by": admin.by}
    )
