"""The accounts of the apps, and opening an app as one of its users."""

import time

import httpx
import pytest

from src.config.env import Config

MARIA = {"id": 41, "name": "Maria", "email": "m@example.com", "app": "gestao"}
CHANGE = {"name": "Maria", "email": "m@example.com", "is_email_confirmed": True}
VISIT = {"reason": "Relatório em branco", "can_change": False}
PATH = "/projects/gestao/accounts/41"


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setattr(Config, "LOGINS_URL", "http://logins")
    monkeypatch.setattr(Config, "LOGINS_ADMIN_KEY", "logins-key")
    monkeypatch.setattr(Config, "GESTAO_URL", "http://gestao")
    monkeypatch.setattr(Config, "GESTAO_ADMIN_KEY", "gestao-key")


def says(status: int, what: str) -> httpx.Response:
    return httpx.Response(status, json={"detail": [{"msg": "x", "type": what}]})


def code_of(answer: httpx.Response) -> str:
    return answer.json()["error"]["code"]


async def test_nothing_without_a_login(browser, world):
    one = browser()
    for method, path, body in (
        ("POST", "/people/search", {}),
        ("GET", "/people/gestao/41", None),
        ("PUT", "/people/gestao/41", CHANGE),
        ("PUT", "/people/gestao/41/blocked", {"is_blocked": True}),
        ("POST", "/people/gestao/41/end", None),
        ("POST", "/people/gestao/41/password-link", None),
        ("POST", "/people/gestao/41/visits", VISIT),
        ("PUT", "/apps/gestao/logins/visits", {"allows_visits": True}),
        ("GET", "/apps/gestao/companies", None),
        ("PUT", "/apps/gestao/limits", {}),
    ):
        assert (await one.ask(method, path, json=body)).status_code == 401, path
    assert not world.asked


async def test_people_of_every_app(admin, world):
    world.answers["logins", "/projects/accounts/search"] = httpx.Response(
        200, json=[MARIA]
    )
    found = await admin.ask("POST", "/people/search", json={"search": "maria"})
    assert found.json() == [MARIA]
    sent = {"search": "maria", "app": "", "offset": 0}
    assert world.asked == [("logins", "POST", "/projects/accounts/search", sent)]
    for wrong in ({"app": "../x"}, {"search": "\x00"}, {"offset": -1}, {"x": 1}):
        refused = await admin.ask("POST", "/people/search", json=wrong)
        assert refused.status_code == 422


async def test_one_with_its_companies(admin, world):
    world.answers["logins", PATH] = httpx.Response(200, json=MARIA)
    of_app = "/admin/people/41/companies"
    world.answers["gestao", of_app] = httpx.Response(200, json=[{"name": "Guincho"}])
    found = (await admin.ask("GET", "/people/gestao/41")).json()
    assert found["companies"] == [{"name": "Guincho"}]
    # Each key only goes to its service
    keys = {
        asked[0]: headers["api-key"]
        for asked, headers in zip(world.asked, world.headers, strict=True)
    }
    assert keys == {"logins": "logins-key", "gestao": "gestao-key"}
    assert world.headers[-1]["x-by"] == "arta:ada"

    world.answers["gestao", of_app] = httpx.ConnectError("down")
    found = (await admin.ask("GET", "/people/gestao/41")).json()
    assert found["name"] == "Maria" and found["is_missing_companies"]
    # An app without companies isn't asked for them
    world.answers["logins", "/projects/loja/accounts/41"] = httpx.Response(200, json={})
    world.asked.clear()
    found = (await admin.ask("GET", "/people/loja/41")).json()
    assert found == {"companies": None, "is_missing_companies": False}
    assert [asked[0] for asked in world.asked] == ["logins"]


async def test_what_changes_an_account_says_who(admin, world):
    for method, what, body in (
        ("PUT", "", CHANGE),
        ("PUT", "/blocked", {"is_blocked": True}),
        ("POST", "/end", None),
        ("POST", "/password-link", None),
    ):
        world.answers["logins", PATH + what] = httpx.Response(204)
        done = await admin.ask(method, f"/people/gestao/41{what}", json=body)
        assert done.status_code == 204, what
        sent = {**(body or {}), "by": "arta:ada"}
        assert world.asked[-1] == ("logins", method, PATH + what, sent)
    lie = {**CHANGE, "by": "arta:someone"}
    refused = await admin.ask("PUT", "/people/gestao/41", json=lie)
    assert refused.status_code == 422


async def test_a_visit_gives_only_a_code(admin, world):
    made = {"code": "c" * 40, "url": "https://gestao.test"}
    world.answers["logins", f"{PATH}/visits"] = httpx.Response(201, json=made)
    opened = await admin.ask("POST", "/people/gestao/41/visits", json=VISIT)
    assert (opened.status_code, opened.json()) == (201, made)
    assert world.asked[-1][3] == {**VISIT, "by": "arta:ada"}
    for wrong in ({}, {"reason": ""}, {"reason": "ab"}, {"reason": "x" * 201}):
        refused = await admin.ask("POST", "/people/gestao/41/visits", json=wrong)
        assert refused.status_code == 422, wrong


async def test_what_opens_an_account_asks_for_the_password(browser, world):
    one = browser()
    asked = await one.begin()
    one.who(asked, auth_time=int(time.time()) - 3600)
    await one.come_back(asked["state"])
    for method, path, body in (
        ("PUT", "/people/gestao/41", CHANGE),
        ("POST", "/people/gestao/41/visits", VISIT),
        ("PUT", "/apps/gestao/logins/visits", {"allows_visits": True}),
    ):
        refused = await one.ask(method, path, json=body)
        assert (refused.status_code, code_of(refused)) == (403, "PASSWORD_AGAIN")
    assert not world.asked


async def test_refusals_are_explained(admin, world):
    for status, what, code in (
        (409, "email_in_use", "EMAIL_IN_USE"),
        (422, "account_name", "WRONG_PERSON_NAME"),
        (422, "account_email", "WRONG_EMAIL"),
    ):
        world.answers["logins", PATH] = says(status, what)
        refused = await admin.ask("PUT", "/people/gestao/41", json=CHANGE)
        assert (refused.status_code, code_of(refused)) == (status, code)
    for what, code in (
        ("visits_off", "VISITS_OFF"),
        ("blocked", "BLOCKED"),
    ):
        world.answers["logins", f"{PATH}/visits"] = says(409, what)
        refused = await admin.ask("POST", "/people/gestao/41/visits", json=VISIT)
        assert code_of(refused) == code
    world.answers["logins", f"{PATH}/visits"] = httpx.Response(
        429, headers={"Retry-After": "90"}
    )
    refused = await admin.ask("POST", "/people/gestao/41/visits", json=VISIT)
    assert (refused.status_code, refused.headers["retry-after"]) == (429, "90")


async def test_visits_are_turned_on_for_each_app(admin, world):
    world.answers["logins", "/projects/gestao/visits"] = httpx.Response(204)
    body = {"allows_visits": True}
    done = await admin.ask("PUT", "/apps/gestao/logins/visits", json=body)
    assert done.status_code == 204
    assert world.asked[-1][3] == {**body, "by": "arta:ada"}
    refused = await admin.ask("PUT", "/apps/backoffice/logins/visits", json=body)
    assert code_of(refused) == "OWN_APP"
