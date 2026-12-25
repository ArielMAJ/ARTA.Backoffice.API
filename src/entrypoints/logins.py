"""How people log in to each app, and where they come back to."""

from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from src.entrypoints.apps import AppId
from src.services import logins
from src.services.access import CurrentAdmin
from src.services.services import Service, ask

router = APIRouter(prefix="/apps/{app}/logins", tags=["Logins"])

Text = Annotated[str, Field(max_length=300)]


class LoginsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Text
    url: Text
    methods: Annotated[list[Annotated[str, Field(max_length=20)]], Field(max_length=10)]
    redirects: Annotated[list[Text], Field(max_length=20)]
    login_url: Text = ""


class ActiveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


@router.put("", status_code=204)
async def change(admin: CurrentAdmin, app: AppId, new: LoginsIn) -> None:
    logins.check(app, new.methods, new.redirects)
    body = {**new.model_dump(), "by": admin.by}
    await ask(Service.LOGINS, "PUT", f"/projects/{app}", json=body)


@router.put("/active", status_code=204)
async def turn(admin: CurrentAdmin, app: AppId, new: ActiveIn) -> None:
    if not new.is_active:
        logins.protect(app)
    body = {"is_active": new.is_active, "by": admin.by}
    await ask(Service.LOGINS, "PUT", f"/projects/{app}/active", json=body)


@router.get("/changes")
async def changes(_: CurrentAdmin, app: AppId) -> list[dict[str, Any]]:
    return await ask(Service.LOGINS, "GET", f"/projects/{app}/changes")
