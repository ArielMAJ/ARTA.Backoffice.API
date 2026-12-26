"""Credits have ids, and people know emails."""

import httpx
import pytest

from src.config.env import Config
from tests.test_apps import ok

ANA = {"id": 7, "name": "Ana", "email": "ana@example.com"}
SEARCH = "/apps/shop/credits/owners/search"


def row(id: str, person: str | None = None) -> dict:
    return {"id": id, "person": person or id, "credits": 5, "used": 1}


@pytest.fixture(autouse=True)
def logins(monkeypatch, world):
    for name, value in (("URL", "http://logins"), ("ADMIN_KEY", "logins-key")):
        monkeypatch.setattr(Config, f"LOGINS_{name}", value)
    world.answers["logins", "/projects/shop/accounts/search"] = ok([ANA])


def sent(world, host: str) -> list[dict]:
    return [body for to, _, _, body in world.asked if to == host]


async def test_the_list_says_whose_each_one_is(admin, world):
    # A company of Ana, her account, and one that nobody knows
    rows = [row("c-1", "7"), row("7"), row("8"), row("c-2", "c-2")]
    world.answers["credits", "/owners"] = ok(rows)
    found = (await admin.ask("POST", SEARCH, json={})).json()
    assert [one["account"] for one in found] == [ANA, ANA, None, None]
    # Only what can be an account is asked, once each
    assert sent(world, "logins") == [{"ids": [7, 8], "email": ""}]


async def test_finds_by_email(admin, world):
    world.answers["credits", "/owners"] = ok([row("7")])
    found = (await admin.ask("POST", SEARCH, json={"search": " ana@ex "})).json()
    assert [(one["id"], one["account"]) for one in found] == [("7", ANA)]
    assert sent(world, "logins") == [{"ids": [], "email": "ana@ex"}]
    assert world.queries["credits", "/owners"]["people"] == ["7"]


@pytest.mark.parametrize(
    ("some", "ids"),
    [
        ([row("9")], ["7"]),
        # The credits are of companies, and an account is not one
        ([row("c-1", "9")], []),
        ([], []),
    ],
)
async def test_an_account_that_never_used_credits(admin, world, some, ids):
    def owners(request: httpx.Request) -> httpx.Response:
        is_search = "search" in request.url.params
        return httpx.Response(200, json=[] if is_search else some)

    world.answers["credits", "/owners"] = owners
    found = (await admin.ask("POST", SEARCH, json={"search": "ana@"})).json()
    assert [one["id"] for one in found] == ids
    assert all(one["is_new"] and one["account"] == ANA for one in found)
    more = await admin.ask("POST", SEARCH, json={"search": "ana@", "offset": 50})
    assert more.json() == []


@pytest.mark.parametrize("answer", [httpx.Response(500), httpx.ReadTimeout("slow")])
async def test_without_the_logins_there_are_still_ids(admin, world, answer):
    world.answers["logins", "/projects/shop/accounts/search"] = answer
    world.answers["credits", "/owners"] = ok([row("7")])
    for search in ("", "7"):
        found = (await admin.ask("POST", SEARCH, json={"search": search})).json()
        assert [(one["id"], one["account"]) for one in found] == [("7", None)]
    # Finding nobody would be a lie
    failed = await admin.ask("POST", SEARCH, json={"search": "ana@example.com"})
    assert failed.status_code == 503


async def test_an_app_without_logins(admin, world):
    path = "/projects/shop/accounts/search"
    world.answers["logins", path] = httpx.Response(404)
    # An older ARTA.Credits doesn't say whose it is
    world.answers["credits", "/owners"] = ok([{"id": "7", "credits": 5, "used": 0}])
    [found] = (await admin.ask("POST", SEARCH, json={"search": "a@b"})).json()
    assert found["account"] is None


async def test_the_page_of_one_owner(admin, world):
    world.answers["credits", "/owners/c-1"] = ok(row("c-1", "7"))
    found = (await admin.ask("GET", "/apps/shop/credits/owners/c-1")).json()
    assert (found["account"], found["history"]) == (ANA, [])


@pytest.mark.parametrize(
    "wrong", [{"search": "a" * 81}, {"search": "\x00"}, {"offset": -1}, {"x": 1}]
)
async def test_wrong_searches(admin, world, wrong):
    assert (await admin.ask("POST", SEARCH, json=wrong)).status_code == 422
    assert not world.asked
