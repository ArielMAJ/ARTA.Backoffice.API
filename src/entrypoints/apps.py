"""The apps and their keys."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Path
from pydantic import BaseModel, ConfigDict, Field

from src.services import apps, logins
from src.services.access import CurrentAdmin, ProvedAdmin
from src.services.services import Service, ask
from src.utils.rate_limits import consume

router = APIRouter(prefix="/apps", tags=["Apps"])

AppId = Annotated[str, Path(pattern=r"^[a-z0-9-]{1,40}$")]


class AppIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,40}$")]
    services: Annotated[list[Service], Field(min_length=1, max_length=4)]
    # Only for the logins
    name: Annotated[str, Field(max_length=300)] = ""
    url: Annotated[str, Field(max_length=300)] = ""


@router.get("")
async def every(_: CurrentAdmin) -> dict[str, Any]:
    return await apps.every()


@router.post("", status_code=201)
async def add(admin: ProvedAdmin, new: AppIn) -> dict[str, str]:
    """Answers the key of each service, which can't be seen again."""
    await consume("key", admin.id)
    services = list(dict.fromkeys(new.services))
    return await apps.add(new.id, services, admin.by, new.name, new.url)


@router.post("/{app}/{service}/keys", status_code=201)
async def add_key(admin: ProvedAdmin, app: AppId, service: Service) -> dict[str, Any]:
    await consume("key", admin.id)
    path = f"/projects/{app}/keys"
    return await ask(service, "POST", path, json={"by": admin.by})


@router.post("/{app}/{service}/keys/{key_id}/revoke", status_code=204)
async def revoke_key(
    admin: ProvedAdmin, app: AppId, service: Service, key_id: int | UUID
) -> None:
    if service is Service.LOGINS:
        logins.protect(app)
    path = f"/projects/{app}/keys/{key_id}/revoke"
    await ask(service, "POST", path, json={"by": admin.by})
