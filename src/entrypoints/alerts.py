"""
The emails to the owner, about new accounts and limits that were reached. ARTA.SSO keeps
which ones are on, and sends them.
"""

from typing import Any, Self

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, model_validator

from src.config.env import Config
from src.exceptions.errors import NotFound, Unavailable
from src.services.access import CurrentAdmin
from src.services.services import Service, ask

router = APIRouter(prefix="/alerts", tags=["Alerts"])


class AlertsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    """What is missing stays as it is"""

    signups: bool | None = None
    limits: bool | None = None

    @model_validator(mode="after")
    def _changes_something(self) -> Self:
        if self.signups is None and self.limits is None:
            raise ValueError("Say what to turn on or off")
        return self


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
    return await _ask("PUT", {**new.model_dump(exclude_none=True), "by": admin.by})
