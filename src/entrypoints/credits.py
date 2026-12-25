"""What each app and each owner in it can spend. ARTA.Credits checks the rules."""

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from src.entrypoints.apps import AppId
from src.services.access import CurrentAdmin
from src.services.services import Service, ask

router = APIRouter(prefix="/apps/{app}/credits", tags=["Credits"])

# Ids that apps choose: numbers and UUIDs, and nothing that changes an address
Owner = Annotated[str, Path(pattern=r"^[A-Za-z0-9_:@-][A-Za-z0-9_.:@-]{0,79}$")]
Days = Annotated[int, Query(ge=1, le=366)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]


async def _ask(app: str, method: str, path: str, **more: Any) -> Any:
    return await ask(Service.CREDITS, method, path, project=app, **more)


@router.get("/rules")
async def get_rules(_: CurrentAdmin, app: AppId) -> dict:
    return await _ask(app, "GET", "/rules")


@router.put("/rules")
async def change_rules(admin: CurrentAdmin, app: AppId, rules: dict[str, Any]) -> dict:
    return await _ask(app, "PUT", "/rules", json={**rules, "changed_by": admin.by})


@router.get("/usage")
async def get_usage(_: CurrentAdmin, app: AppId, days: Days = 30) -> dict:
    return await _ask(app, "GET", "/usage", params={"days": days})


@router.get("/owners")
async def list_owners(
    _: CurrentAdmin,
    app: AppId,
    search: Annotated[str, Query(max_length=80, pattern=r"^[^\x00]*$")] = "",
    days: Days = 30,
    offset: Offset = 0,
) -> list[dict]:
    params = {"search": search, "days": days, "offset": offset, "limit": 50}
    return await _ask(app, "GET", "/owners", params=params)


@router.get("/owners/{owner}")
async def get_owner(_: CurrentAdmin, app: AppId, owner: Owner) -> dict:
    """What it has, and where that came from."""
    found = await _ask(app, "GET", f"/owners/{owner}")
    return {**found, "history": await _ask(app, "GET", f"/owners/{owner}/history")}


class GiftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Annotated[int, Field(ge=-1_000_000, le=1_000_000)]
    """Negative takes them back"""


@router.post("/owners/{owner}/gifts", status_code=204)
async def give(admin: CurrentAdmin, app: AppId, owner: Owner, gift: GiftIn) -> None:
    body = {"amount": gift.amount, "given_by": admin.by}
    await _ask(app, "POST", f"/owners/{owner}/gifts", json=body)


@router.put("/owners/{owner}/rules", status_code=204)
async def change_owner(
    admin: CurrentAdmin, app: AppId, owner: Owner, rules: dict[str, Any]
) -> None:
    body = {**rules, "changed_by": admin.by}
    await _ask(app, "PUT", f"/owners/{owner}/rules", json=body)
