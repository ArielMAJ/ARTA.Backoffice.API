"""What only one app has, asked to the app itself."""

from uuid import uuid4

import httpx
import pytest

from src.config.env import Config

LIMITS = {
    "short_audio": 15,
    "longest_audio": 60,
    "photo_mb": 2.0,
    "files": 4,
    "mcp_daily": 2000,
}


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setattr(Config, "GESTAO_URL", "http://gestao")
    monkeypatch.setattr(Config, "GESTAO_ADMIN_KEY", "gestao-key")


async def test_only_the_app_that_has_them(admin, world, monkeypatch):
    assert (await admin.ask("GET", "/apps")).json()["with_companies"] == ["gestao"]
    assert (await admin.ask("GET", "/apps/loja/companies")).status_code == 404
    monkeypatch.setattr(Config, "GESTAO_ADMIN_KEY", "")
    assert (await admin.ask("GET", "/apps")).json()["with_companies"] == []
    world.asked.clear()
    assert (await admin.ask("GET", "/apps/gestao/companies")).status_code == 404
    assert not world.asked


async def test_companies_and_their_use(admin, world):
    company = uuid4()
    for path, asked in (
        ("companies?search=boa&offset=50", "/admin/companies"),
        ("companies/totals", "/admin/totals"),
        (f"companies/{company}", f"/admin/companies/{company}"),
        ("ai", "/admin/ai"),
        ("limits", "/admin/limits"),
    ):
        given = [{"it": asked}] if asked.endswith("companies") else {"it": asked}
        world.answers["gestao", asked] = httpx.Response(200, json=given)
        found = await admin.ask("GET", f"/apps/gestao/{path}")
        assert found.json() == given
        assert world.headers[-1]["api-key"] == "gestao-key"
        assert world.headers[-1]["x-by"] == "arta:ada"
    query = world.queries["gestao", "/admin/companies"]
    assert query == {"search": ["boa"], "offset": ["50"]}
    assert (await admin.ask("GET", "/apps/gestao/companies/1")).status_code == 422


async def test_suspending_changes_nothing_else(admin, world):
    path = f"/admin/companies/{uuid4()}"

    def answer(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"ai_daily_limit": 7, "suspended": False})
        return httpx.Response(204)

    world.answers["gestao", path] = answer
    done = await admin.ask(
        "PUT", f"/apps/gestao{path.removeprefix('/admin')}", json={"suspended": True}
    )
    assert done.status_code == 204
    assert world.asked[-1] == (
        "gestao",
        "PUT",
        path,
        {"suspended": True, "ai_daily_limit": 7},
    )


async def test_the_limits_of_what_is_sent(admin, world):
    world.answers["gestao", "/admin/limits"] = httpx.Response(200, json=LIMITS)
    done = await admin.ask("PUT", "/apps/gestao/limits", json=LIMITS)
    assert done.json() == LIMITS and world.asked[-1][3] == LIMITS
    for wrong in ({}, {**LIMITS, "files": -1}, {**LIMITS, "more": 1}):
        refused = await admin.ask("PUT", "/apps/gestao/limits", json=wrong)
        assert refused.status_code == 422
