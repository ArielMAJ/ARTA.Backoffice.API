"""
When the owner gets an email about new accounts, traffic and errors. ARTA.Notifications
checks the values, and sends the emails.
"""

from typing import Any

from fastapi import APIRouter

from src.config.env import Config
from src.exceptions.errors import NotFound, Unavailable
from src.services.access import CurrentAdmin
from src.services.services import Own, ask

router = APIRouter(prefix="/alerts", tags=["Alerts"])


async def _ask(method: str, json: Any = None) -> dict[str, Any]:
    not_set = Unavailable(code="ALERTS_NOT_SET")
    if not (Config.ALERTS_URL and Config.ALERTS_ADMIN_KEY):
        raise not_set
    try:
        return await ask(Own.ALERTS, method, "/alerts", json=json)
    except NotFound:
        # A version from before the alerts
        raise not_set from None


@router.get("")
async def show(_: CurrentAdmin) -> dict[str, Any]:
    return await _ask("GET")


@router.put("")
async def change(admin: CurrentAdmin, rules: dict[str, Any]) -> dict[str, Any]:
    return await _ask("PUT", {**rules, "changed_by": admin.by})
