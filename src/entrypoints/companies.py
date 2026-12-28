"""The companies of an app and how its AI is used, which the app itself knows."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field

from src.entrypoints.apps import AppId
from src.services import own
from src.services.access import CurrentAdmin

router = APIRouter(prefix="/apps/{app}", tags=["Companies"])


@router.get("/companies")
async def search(
    admin: CurrentAdmin,
    app: AppId,
    search: Annotated[str, Query(max_length=100, pattern=r"^[^\x00]*$")] = "",
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> list[dict]:
    params = {"search": search.strip(), "offset": offset}
    return await own.ask(app, admin.by, "GET", "/companies", params=params)


@router.get("/companies/totals")
async def totals(admin: CurrentAdmin, app: AppId) -> dict:
    return await own.ask(app, admin.by, "GET", "/totals")


@router.get("/companies/{company}")
async def show(admin: CurrentAdmin, app: AppId, company: UUID) -> dict:
    return await own.ask(app, admin.by, "GET", f"/companies/{company}")


class CompanyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suspended: bool


@router.put("/companies/{company}", status_code=204)
async def change(
    admin: CurrentAdmin, app: AppId, company: UUID, new: CompanyIn
) -> None:
    path = f"/companies/{company}"
    # What isn't changed here stays as it is
    now = await own.ask(app, admin.by, "GET", path)
    body = {"suspended": new.suspended, "ai_daily_limit": now["ai_daily_limit"]}
    await own.ask(app, admin.by, "PUT", path, json=body)


@router.get("/ai")
async def ai(admin: CurrentAdmin, app: AppId) -> dict:
    """How much is corrected, how long it takes and what it costs."""
    return await own.ask(app, admin.by, "GET", "/ai")


@router.get("/limits")
async def get_limits(admin: CurrentAdmin, app: AppId) -> dict:
    return await own.ask(app, admin.by, "GET", "/limits")


class LimitsIn(BaseModel):
    """What can be sent to the AI. The app checks the values"""

    model_config = ConfigDict(extra="forbid")

    short_audio: Annotated[int, Field(ge=0, le=100_000)]
    longest_audio: Annotated[int, Field(ge=0, le=100_000)]
    photo_mb: Annotated[float, Field(ge=0, le=1000, allow_inf_nan=False)]
    files: Annotated[int, Field(ge=0, le=1000)]
    mcp_daily: Annotated[int, Field(ge=0, le=10_000_000)]


@router.put("/limits")
async def change_limits(
    admin: CurrentAdmin, app: AppId, new: LimitsIn
) -> dict[str, Any]:
    return await own.ask(app, admin.by, "PUT", "/limits", json=new.model_dump())
