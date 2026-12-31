"""How people log in to each app, and where they come back to."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from src.entrypoints.apps import AppId
from src.services import logins
from src.services.access import CurrentAdmin, ProvedAdmin
from src.services.services import Service, ask

router = APIRouter(prefix="/apps/{app}/logins", tags=["Logins"])

Text = Annotated[str, Field(max_length=300)]


class AccessIn(BaseModel):
    """Who can have an account, who can log in, and how many. ARTA.SSO checks it"""

    model_config = ConfigDict(extra="forbid")

    who_registers: Literal["everyone", "list", "nobody"]
    who_enters: Literal["everyone", "list"]
    emails: Annotated[list[Text], Field(max_length=1000)]
    max_accounts: int | None
    max_online: int | None


class DurationIn(BaseModel):
    """How long a login works, and how many each account can have. ARTA.SSO checks it"""

    model_config = ConfigDict(extra="forbid")

    idle_minutes: int
    max_minutes: int
    one_login: bool


class LoginsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Text
    url: Text
    methods: Annotated[list[Annotated[str, Field(max_length=20)]], Field(max_length=10)]
    redirects: Annotated[list[Text], Field(max_length=20)]
    login_url: Text = ""
    access: AccessIn | None = None
    duration: DurationIn | None = None


class ActiveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


@router.put("", status_code=204)
async def change(admin: ProvedAdmin, app: AppId, new: LoginsIn) -> None:
    enters = new.access.who_enters if new.access else "everyone"
    logins.check(app, new.methods, new.redirects, enters)
    body = {**new.model_dump(exclude_none=False), "by": admin.by}
    for part in ("access", "duration"):
        if body[part] is None:
            # An older ARTA.SSO doesn't know it
            del body[part]
    await ask(Service.LOGINS, "PUT", f"/projects/{app}", json=body)


@router.put("/active", status_code=204)
async def turn(admin: ProvedAdmin, app: AppId, new: ActiveIn) -> None:
    if not new.is_active:
        logins.protect(app)
    body = {"is_active": new.is_active, "by": admin.by}
    await ask(Service.LOGINS, "PUT", f"/projects/{app}/active", json=body)


class VisitsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allows_visits: bool


@router.put("/visits", status_code=204)
async def allow_visits(admin: ProvedAdmin, app: AppId, new: VisitsIn) -> None:
    """If this app can be opened as one of its users. Off ends the open ones."""
    logins.protect(app)
    body = {"allows_visits": new.allows_visits, "by": admin.by}
    await ask(Service.LOGINS, "PUT", f"/projects/{app}/visits", json=body)


@router.get("/changes")
async def changes(_: CurrentAdmin, app: AppId) -> list[dict[str, Any]]:
    return await ask(Service.LOGINS, "GET", f"/projects/{app}/changes")
