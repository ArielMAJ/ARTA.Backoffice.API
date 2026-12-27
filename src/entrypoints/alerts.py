"""
The emails to the owner. ARTA.SSO keeps and sends the ones about new accounts and limits
that were reached, and ARTA.Billing the ones about payments.
"""

from typing import Any, Self

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, model_validator

from src.config.env import Config
from src.exceptions.errors import ApiError, NotFound, Unavailable
from src.services.access import CurrentAdmin
from src.services.services import Service, ask

router = APIRouter(prefix="/alerts", tags=["Alerts"])


class AlertsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    """What is missing stays as it is"""

    signups: bool | None = None
    limits: bool | None = None
    payments: bool | None = None

    @model_validator(mode="after")
    def _changes_something(self) -> Self:
        if not self.model_dump(exclude_none=True):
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


async def _payments() -> dict[str, Any]:
    """Nothing when it can't be known, so that the others can still be changed."""
    if not Config.BILLING_ADMIN_KEY:
        return {}
    try:
        found = await ask(Service.BILLING, "GET", "/alerts")
    except ApiError:
        return {}
    return {} if found["payments"] is None else found


@router.get("")
async def show(_: CurrentAdmin) -> dict[str, Any]:
    return {**await _ask("GET"), **await _payments()}


@router.put("")
async def change(admin: CurrentAdmin, new: AlertsIn) -> dict[str, Any]:
    changes = new.model_dump(exclude_none=True)
    payments = changes.pop("payments", None)
    if payments is not None:
        if not Config.BILLING_ADMIN_KEY:
            raise Unavailable(code="ALERTS_NOT_SET")
        body = {"payments": payments, "by": admin.by}
        await ask(Service.BILLING, "PUT", "/alerts", json=body)
    if changes:
        return {
            **await _ask("PUT", {**changes, "by": admin.by}),
            **await _payments(),
        }
    return {**await _ask("GET"), **await _payments()}
