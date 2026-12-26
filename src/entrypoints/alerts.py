"""If the owner gets an email at each new account. ARTA.SSO keeps it, and sends them."""

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from src.config.env import Config
from src.exceptions.errors import NotFound, Unavailable
from src.services.access import CurrentAdmin
from src.services.services import Service, ask

router = APIRouter(prefix="/alerts", tags=["Alerts"])


class AlertsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signups: bool


async def _ask(method: str, json: Any = None) -> dict[str, Any]:
    not_set = Unavailable(code="ALERTS_NOT_SET")
    if not Config.LOGINS_ADMIN_KEY:
        raise not_set
    try:
        return await ask(Service.LOGINS, method, "/alerts", json=json)
    except NotFound:
        # An older version of it
        raise not_set from None


@router.get("")
async def show(_: CurrentAdmin) -> dict[str, Any]:
    return await _ask("GET")


@router.put("")
async def change(admin: CurrentAdmin, new: AlertsIn) -> dict[str, Any]:
    return await _ask("PUT", {**new.model_dump(), "by": admin.by})
