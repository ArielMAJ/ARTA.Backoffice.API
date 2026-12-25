"""The apps, as all the services together see them."""

import asyncio
from typing import Any

from src.exceptions.errors import ApiError, Conflict
from src.services.services import Service, ask


async def _projects_of(service: Service) -> dict[str, Any] | None:
    """None when the service doesn't answer, so that the others can still be seen."""
    try:
        return {one["id"]: one for one in await ask(service, "GET", "/projects")}
    except ApiError:
        return None


async def every() -> dict[str, Any]:
    found = dict(
        zip(
            Service,
            await asyncio.gather(*(_projects_of(one) for one in Service)),
            strict=True,
        )
    )
    ids = sorted({id for projects in found.values() for id in projects or {}})
    return {
        "apps": [
            {"id": id, **{name: (all or {}).get(id) for name, all in found.items()}}
            for id in ids
        ],
        "unavailable": [name for name, all in found.items() if all is None],
    }


async def add(id: str, services: list[Service], by: str) -> dict[str, str]:
    """
    The first key of each service. If one refuses, the others stay, and it can be tried
    again only with the one that is missing.
    """
    keys: dict[str, str] = {}
    for service in services:
        try:
            made = await ask(service, "POST", "/projects", json={"id": id, "by": by})
        except ApiError as error:
            if not keys:
                raise
            # The keys that were made can't be seen again, so they can't be lost
            return {**keys, "problem": error.code, "missing": service}
        keys[service] = made["key"]
    if not keys:
        raise Conflict()
    return keys
