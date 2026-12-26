"""What is on in each app, and for whom. ARTA.Flags checks the rules."""

from typing import Annotated, Any

from fastapi import APIRouter, Path

from src.entrypoints.apps import AppId
from src.services.access import CurrentAdmin
from src.services.services import Service, ask

router = APIRouter(prefix="/apps/{app}/flags", tags=["Flags"])

Key = Annotated[str, Path(pattern=r"^[a-z][a-z0-9-]{0,59}$")]


@router.get("")
async def get_flags(_: CurrentAdmin, app: AppId) -> list[dict]:
    return await ask(Service.FLAGS, "GET", "/flags", project=app)


@router.put("/{key}")
async def change_flag(
    admin: CurrentAdmin, app: AppId, key: Key, rules: dict[str, Any]
) -> dict:
    # The app shows this one to its admins, so here it is the name
    body = {**rules, "changed_by": admin.name or admin.by}
    return await ask(Service.FLAGS, "PUT", f"/flags/{key}", project=app, json=body)


@router.delete("/{key}", status_code=204)
async def delete_flag(_: CurrentAdmin, app: AppId, key: Key) -> None:
    await ask(Service.FLAGS, "DELETE", f"/flags/{key}", project=app)


@router.get("/{key}/changes")
async def get_changes(_: CurrentAdmin, app: AppId, key: Key) -> list[dict]:
    return await ask(Service.FLAGS, "GET", f"/flags/{key}/changes", project=app)
