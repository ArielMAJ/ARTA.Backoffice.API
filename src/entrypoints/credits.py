"""What each app and each owner in it can spend. ARTA.Credits checks the rules."""

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from src.entrypoints.apps import AppId
from src.services import accounts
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


class OwnersIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search: Annotated[str, Field(max_length=80, pattern=r"^[^\x00]*$")] = ""
    """A part of the id, or of the email of the account"""
    days: Annotated[int, Field(ge=1, le=366)] = 30
    offset: Annotated[int, Field(ge=0, le=1_000_000)] = 0


@router.post("/owners/search")
async def find_owners(_: CurrentAdmin, app: AppId, given: OwnersIn) -> list[dict]:
    """The same, with whose each one is. It is a POST so that no email is in the log."""
    search = given.search.strip()
    # Who writes an email has to know when it can't be searched
    find = accounts.find if "@" in search else accounts.find_if_possible
    known = await find(app, email=search) if search else []
    params = {
        "search": search,
        "days": given.days,
        "offset": given.offset,
        "limit": 50,
        "people": [str(one["id"]) for one in known],
    }
    rows = await _ask(app, "GET", "/owners", params=params)
    if known and not given.offset and len(rows) < 50:
        rows += await _without_credits(app, rows, known)
    return await _with_accounts(app, rows, known)


async def _without_credits(app: str, rows: list[dict], known: list[dict]) -> list[dict]:
    """
    The accounts that never used credits, so that they can be changed before. Only where
    the credits are of the accounts, and not of something else, such as companies.
    """
    some = rows or await _ask(app, "GET", "/owners", params={"limit": 1})
    if not some or some[0].get("person") != some[0]["id"]:
        return []
    listed = {row["id"] for row in rows}
    new = {"credits": 0, "used": 0, "last_used_at": None, "is_new": True}
    return [
        {"id": str(one["id"]), "person": str(one["id"]), **new}
        for one in known
        if str(one["id"]) not in listed
    ]


async def _with_accounts(app: str, rows: list[dict], known: list[dict]) -> list[dict]:
    by_id = {str(one["id"]): one for one in known}
    missing = [row.get("person") for row in rows if row.get("person") not in by_id]
    found = await accounts.find_if_possible(app, people=missing)
    by_id |= {str(one["id"]): one for one in found}
    return [{**row, "account": by_id.get(row.get("person"))} for row in rows]


@router.get("/owners/{owner}")
async def get_owner(_: CurrentAdmin, app: AppId, owner: Owner) -> dict:
    """What it has, where that came from, and whose it is."""
    found = await _ask(app, "GET", f"/owners/{owner}")
    history = await _ask(app, "GET", f"/owners/{owner}/history")
    [row] = await _with_accounts(app, [found], [])
    return {**row, "history": history}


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
