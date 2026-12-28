"""The accounts of every app, and opening an app as one of its users."""

from typing import Annotated, Any

from fastapi import APIRouter, Path
from pydantic import BaseModel, ConfigDict, Field

from src.entrypoints.apps import AppId
from src.services import people
from src.services.access import CurrentAdmin, ProvedAdmin
from src.services.services import Service, ask
from src.utils.rate_limits import consume

router = APIRouter(prefix="/people", tags=["People"])

PersonId = Annotated[int, Path(ge=1, le=2**31 - 1)]


class SearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search: Annotated[str, Field(max_length=100, pattern=r"^[^\x00]*$")] = ""
    app: Annotated[str, Field(pattern=r"^[a-z0-9-]{0,40}$")] = ""
    offset: Annotated[int, Field(ge=0, le=1_000_000)] = 0


@router.post("/search")
async def search(_: CurrentAdmin, given: SearchIn) -> list[dict]:
    """In every app or in one. It is a POST so that no name or email is in the log."""
    path = "/projects/accounts/search"
    return await ask(Service.LOGINS, "POST", path, json=given.model_dump())


@router.get("/{app}/{person}")
async def show(admin: CurrentAdmin, app: AppId, person: PersonId) -> dict[str, Any]:
    return await people.whole(app, person, admin.by)


class PersonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(max_length=300)]
    email: Annotated[str, Field(max_length=300)]
    is_email_confirmed: bool


@router.put("/{app}/{person}", status_code=204)
async def change(
    admin: ProvedAdmin, app: AppId, person: PersonId, new: PersonIn
) -> None:
    """Who has the email can open the account, so it asks for the password again."""
    await people.act(admin, "PUT", app, person, "", new.model_dump())


class BlockedIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_blocked: bool


@router.put("/{app}/{person}/blocked", status_code=204)
async def block(
    admin: CurrentAdmin, app: AppId, person: PersonId, new: BlockedIn
) -> None:
    await people.act(admin, "PUT", app, person, "/blocked", new.model_dump())


@router.post("/{app}/{person}/end", status_code=204)
async def end_logins(admin: CurrentAdmin, app: AppId, person: PersonId) -> None:
    await people.act(admin, "POST", app, person, "/end")


@router.post("/{app}/{person}/password-link", status_code=204)
async def send_password_link(admin: CurrentAdmin, app: AppId, person: PersonId) -> None:
    await consume("email", admin.id)
    await people.act(admin, "POST", app, person, "/password-link")


class VisitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, Field(min_length=3, max_length=200, pattern=r"^[^\x00]*$")]
    can_change: bool = False


@router.post("/{app}/{person}/visits", status_code=201)
async def visit(
    admin: ProvedAdmin, app: AppId, person: PersonId, new: VisitIn
) -> dict[str, str]:
    """A code that opens the app as this user, once. It never is a login of theirs."""
    return await people.act(admin, "POST", app, person, "/visits", new.model_dump())
