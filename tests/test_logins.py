"""How people log in to each app, which ARTA.SSO keeps."""

import time

import httpx
import pytest

from src.config.env import Config
from src.exceptions.errors import NotFound
from src.services.services import Service, ask

HERE = "https://api.test/login/arta"
WHAT = {
    "name": "Loja",
    "url": "https://loja.test",
    "methods": ["password", "arta"],
    "redirects": ["https://loja.test/login/arta"],
    "login_url": "",
}

ACCESS = {
    "who_registers": "list",
    "who_enters": "everyone",
    "emails": ["ana@example.com"],
    "max_accounts": 100,
    "max_online": None,
}


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setattr(Config, "LOGINS_URL", "http://logins")
    monkeypatch.setattr(Config, "LOGINS_ADMIN_KEY", "logins-key")


def says(status: int, what: str) -> httpx.Response:
    return httpx.Response(status, json={"detail": [{"msg": "x", "type": what}]})


async def test_nothing_without_a_login(browser, world):
    one = browser()
    for method, path in (
        ("PUT", "/apps/loja/logins"),
        ("PUT", "/apps/loja/logins/active"),
        ("GET", "/apps/loja/logins/changes"),
        ("POST", "/apps/loja/logins/keys"),
    ):
        assert (await one.ask(method, path, json={})).status_code == 401, path
    assert not world.asked


async def test_only_appear_when_they_are_set(admin, world, monkeypatch):
    found = (await admin.ask("GET", "/apps")).json()
    assert found["services"] == ["credits", "flags", "logins"]
    monkeypatch.setattr(Config, "LOGINS_ADMIN_KEY", "")
    found = (await admin.ask("GET", "/apps")).json()
    assert found["services"] == ["credits", "flags"] and not found["unavailable"]


async def test_a_new_app_with_its_name_and_address(admin, world):
    world.answers["logins", "/projects"] = httpx.Response(201, json={"key": "l"})
    body = {
        "id": "loja",
        "services": ["logins"],
        "name": "Loja",
        "url": "https://l.test",
    }
    made = await admin.ask("POST", "/apps", json=body)
    assert made.json() == {"logins": "l"}
    sent = {"id": "loja", "by": "arta:ada", "name": "Loja", "url": "https://l.test"}
    assert world.asked == [("logins", "POST", "/projects", sent)]
    assert world.headers[-1]["api-key"] == "logins-key"


async def test_changes_say_who(admin, world):
    world.answers["logins", "/projects/loja"] = httpx.Response(204)
    assert (await admin.ask("PUT", "/apps/loja/logins", json=WHAT)).status_code == 204
    assert world.asked[-1][3] == {**WHAT, "by": "arta:ada"}
    lie = {**WHAT, "by": "arta:someone"}
    assert (await admin.ask("PUT", "/apps/loja/logins", json=lie)).status_code == 422
    world.answers["logins", "/projects/loja/active"] = httpx.Response(204)
    body = {"is_active": False}
    await admin.ask("PUT", "/apps/loja/logins/active", json=body)
    assert world.asked[-1][3] == {"is_active": False, "by": "arta:ada"}


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (says(422, "redirects"), "WRONG_RETURN"),
        (says(422, "url"), "WRONG_ADDRESS"),
        (says(422, "something new"), "WRONG_INPUT"),
        (httpx.Response(422, json={"detail": "?"}), "WRONG_INPUT"),
        (says(409, "last_key"), "LAST_KEY"),
        (says(409, "exists"), "CONFLICT"),
    ],
)
async def test_what_is_wrong(admin, world, answer, code):
    world.answers["logins", "/projects/loja"] = answer
    refused = await admin.ask("PUT", "/apps/loja/logins", json=WHAT)
    assert refused.json()["error"]["code"] == code


async def test_nobody_locks_the_backoffice_from_inside(admin, world):
    own = {**WHAT, "redirects": [HERE]}
    for method, path, body in (
        ("PUT", "/apps/backoffice/logins", {**own, "methods": ["password"]}),
        ("PUT", "/apps/backoffice/logins", WHAT),
        ("PUT", "/apps/backoffice/logins/active", {"is_active": False}),
        ("POST", "/apps/backoffice/logins/keys/1/revoke", {}),
    ):
        refused = await admin.ask(method, path, json=body)
        assert refused.json()["error"]["code"] == "OWN_APP", path
    assert not world.asked
    world.answers["logins", "/projects/backoffice"] = httpx.Response(204)
    fine = await admin.ask("PUT", "/apps/backoffice/logins", json=own)
    assert fine.status_code == 204
    closed = {**own, "access": {**ACCESS, "who_enters": "list"}}
    refused = await admin.ask("PUT", "/apps/backoffice/logins", json=closed)
    assert refused.json()["error"]["code"] == "OWN_APP"


async def test_who_gets_in(admin, world):
    world.answers["logins", "/projects/loja"] = httpx.Response(204)
    body = {**WHAT, "access": ACCESS}
    assert (await admin.ask("PUT", "/apps/loja/logins", json=body)).status_code == 204
    assert world.asked[-1][3]["access"] == ACCESS
    for wrong in ({"who_registers": "me"}, {"max_online": "many"}, {"emails": None}):
        body = {**WHAT, "access": {**ACCESS, **wrong}}
        refused = await admin.ask("PUT", "/apps/loja/logins", json=body)
        assert refused.status_code == 422
    assert len(world.asked) == 1


DURATION = {"idle_minutes": 43200, "max_minutes": 129600, "one_login": False}


async def test_how_long_a_login_lasts(admin, world):
    world.answers["logins", "/projects/loja"] = httpx.Response(204)
    body = {**WHAT, "duration": DURATION}
    assert (await admin.ask("PUT", "/apps/loja/logins", json=body)).status_code == 204
    assert world.asked[-1][3]["duration"] == DURATION
    # An older site doesn't say it, and an older ARTA.SSO doesn't know it
    assert (await admin.ask("PUT", "/apps/loja/logins", json=WHAT)).status_code == 204
    assert not {"duration", "access"} & set(world.asked[-1][3])
    for wrong in ({"idle_minutes": "long"}, {"one_login": None}, {"other": 1}):
        body = {**WHAT, "duration": {**DURATION, **wrong}}
        refused = await admin.ask("PUT", "/apps/loja/logins", json=body)
        assert refused.status_code == 422
    assert len(world.asked) == 2


CHANGES = [
    ("POST", "/apps", {"id": "loja", "services": ["flags"]}),
    ("POST", "/apps/loja/credits/keys", {}),
    ("POST", "/apps/loja/flags/keys/1/revoke", {}),
    ("PUT", "/apps/loja/logins", WHAT),
    ("PUT", "/apps/loja/logins/active", {"is_active": False}),
]


async def test_what_matters_most_asks_for_the_password_again(browser, world):
    one = browser()
    asked = await one.begin("/apps/loja/logins")
    assert "prompt" not in asked
    # It was already logged in there, since some time ago
    one.who(asked, auth_time=int(time.time()) - 16 * 60)
    await one.come_back(asked["state"])
    for method, path, body in CHANGES:
        refused = await one.ask(method, path, json=body)
        assert refused.status_code == 403, path
        assert refused.json()["error"]["code"] == "PASSWORD_AGAIN"
    assert not world.asked
    # The rest goes on
    assert (await one.ask("GET", "/apps")).status_code == 200

    asked = await one.begin("/apps/loja/logins", again=True)
    assert asked["prompt"] == "login"
    one.who(asked)
    back = await one.come_back(asked["state"])
    assert back == "https://app.test/apps/loja/logins"
    world.answers["logins", "/projects/loja"] = httpx.Response(204)
    assert (await one.ask("PUT", "/apps/loja/logins", json=WHAT)).status_code == 204


@pytest.mark.parametrize("claims", [{"auth_time": 1}, {"auth_time": None}])
async def test_the_password_has_to_be_really_asked(browser, world, claims):
    """Someone takes `prompt` out of the address on the way to the ARTA account."""
    one = browser()
    asked = await one.begin(again=True)
    one.who(asked, **claims)
    where = await one.come_back(asked["state"])
    assert where == "https://app.test/login#problem=LOGIN_FAILED"


@pytest.mark.parametrize(
    "path", ["", "/..", "/a/../b", "//evil.test", "/a?b=1", "/a%2Fb"]
)
async def test_nothing_leaves_the_service(world, path):
    with pytest.raises(NotFound):
        await ask(Service.LOGINS, "GET", path)
    assert not world.asked
