"""What each app sells: plans, coupons and who pays. ARTA.Billing checks the rules."""

import asyncio
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query

from src.entrypoints.apps import AppId
from src.exceptions.errors import ApiError
from src.services import own
from src.services.access import CurrentAdmin, ProvedAdmin
from src.services.services import Service, ask

MOST_ALIKE = 10
router = APIRouter(prefix="/apps/{app}/billing", tags=["Plans"])


async def _ask(app: str, method: str, path: str, **more: Any) -> Any:
    return await ask(Service.BILLING, method, path, project=app, **more)


@router.get("/offer")
async def get_offer(_: CurrentAdmin, app: AppId) -> dict:
    return await _ask(app, "GET", "/offer")


@router.put("/offer")
async def change_offer(admin: ProvedAdmin, app: AppId, offer: dict[str, Any]) -> dict:
    """Prices and limits, and if anything is sold. It needs the password again."""
    return await _ask(app, "PUT", "/offer", json={**offer, "changed_by": admin.by})


@router.get("/coupons")
async def get_coupons(_: CurrentAdmin, app: AppId) -> list[dict]:
    return await _ask(app, "GET", "/coupons")


@router.post("/coupons", status_code=201)
async def add_coupon(admin: ProvedAdmin, app: AppId, coupon: dict[str, Any]) -> dict:
    body = {**coupon, "created_by": admin.by}
    return await _ask(app, "POST", "/coupons", json=body)


@router.post("/coupons/{coupon}/disable", status_code=204)
async def turn_off_coupon(_: CurrentAdmin, app: AppId, coupon: UUID) -> None:
    await _ask(app, "POST", f"/coupons/{coupon}/disable")


@router.get("/subscribers")
async def get_subscribers(
    _: CurrentAdmin,
    app: AppId,
    search: Annotated[str, Query(max_length=80, pattern=r"^[^\x00]*$")] = "",
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> list[dict]:
    params = {"search": search, "offset": offset, "limit": 50}
    return await _ask(app, "GET", "/subscribers", params=params)


@router.get("/overview")
async def get_overview(_: CurrentAdmin, app: AppId) -> dict:
    return await _ask(app, "GET", "/overview")


@router.get("/trials")
async def get_trials(admin: CurrentAdmin, app: AppId) -> dict:
    """Who already had one, and who may be the same person, with their names."""
    found = await _ask(app, "GET", "/trials")
    alike = found["alike"][:MOST_ALIKE]
    owners = sorted({owner for one in alike for owner in one["owners"]})
    names = await asyncio.gather(*(_name(app, admin.by, one) for one in owners))
    known = {one: name for one, name in zip(owners, names, strict=True) if name}
    return {**found, "alike": alike, "names": known}


async def _name(app: str, by: str, owner: str) -> str | None:
    """Billing only knows the ids. Without an answer, the id is what is shown."""
    try:
        return (await own.ask(app, by, "GET", f"/companies/{UUID(owner)}"))["name"]
    except (ApiError, ValueError, KeyError):
        return None
