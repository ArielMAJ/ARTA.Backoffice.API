import httpx
import pytest

PROJECT = {"in_settings": False, "keys": []}


def ok(json=None, status=200):
    return (
        httpx.Response(status, json=json) if json is not None else httpx.Response(204)
    )


async def test_nothing_without_a_login(browser, world):
    one = browser()
    for method, path in (
        ("GET", "/apps"),
        ("POST", "/apps"),
        ("POST", "/apps/a/credits/keys"),
        ("POST", "/apps/a/flags/keys/1/revoke"),
        ("GET", "/apps/a/flags"),
        ("PUT", "/apps/a/flags/x"),
        ("DELETE", "/apps/a/flags/x"),
        ("GET", "/apps/a/flags/x/changes"),
        ("GET", "/apps/a/credits/rules"),
        ("PUT", "/apps/a/credits/rules"),
        ("GET", "/apps/a/credits/usage"),
        ("GET", "/apps/a/credits/owners"),
        ("POST", "/apps/a/credits/owners/search"),
        ("GET", "/apps/a/credits/owners/7"),
        ("POST", "/apps/a/credits/owners/7/gifts"),
        ("PUT", "/apps/a/credits/owners/7/rules"),
        ("POST", "/logout"),
    ):
        assert (await one.ask(method, path, json={})).status_code == 401, path
    assert not world.asked


async def test_another_site_changes_nothing(admin, world):
    for origin in ("https://evil.com", "null", "", "https://app.test.evil.com"):
        body = {"amount": 1000}
        path = "/apps/gestao/credits/owners/7/gifts"
        assert (await admin.ask("POST", path, origin, json=body)).status_code == 403
    assert not world.asked


async def test_the_apps_of_every_service(admin, world):
    world.answers["credits", "/projects"] = ok([{"id": "gestao", **PROJECT}])
    world.answers["flags", "/projects"] = ok(
        [{"id": "a", **PROJECT}, {"id": "gestao", **PROJECT}]
    )
    found = (await admin.ask("GET", "/apps")).json()
    assert [one["id"] for one in found["apps"]] == ["a", "gestao"]
    assert found["apps"][0]["credits"] is None
    assert found["unavailable"] == []
    # Each service gets its own key
    keys = {h["host"]: h["api-key"] for h in world.headers}
    assert keys == {"credits": "credits-key", "flags": "flags-key"}


@pytest.mark.parametrize("problem", [httpx.ReadTimeout("slow"), httpx.Response(500)])
async def test_one_service_down_does_not_hide_the_others(admin, world, problem):
    world.answers["credits", "/projects"] = problem
    world.answers["flags", "/projects"] = ok([{"id": "gestao", **PROJECT}])
    found = (await admin.ask("GET", "/apps")).json()
    assert found["unavailable"] == ["credits"]
    assert len(found["apps"]) == 1
    world.answers["credits", "/rules"] = problem
    down = await admin.ask("GET", "/apps/gestao/credits/rules")
    error = down.json()["error"]
    assert (down.status_code, error["service"]) == (503, "credits")


async def test_a_new_app(admin, world):
    world.answers["credits", "/projects"] = ok({"id": 1, "key": "c"}, 201)
    world.answers["flags", "/projects"] = ok({"id": 1, "key": "f"}, 201)
    body = {"id": "loja", "services": ["credits", "flags"]}
    made = await admin.ask("POST", "/apps", json=body)
    assert (made.status_code, made.json()) == (201, {"credits": "c", "flags": "f"})
    sent = {"id": "loja", "by": "arta:ada"}
    assert world.asked == [
        ("credits", "POST", "/projects", sent),
        ("flags", "POST", "/projects", sent),
    ]


async def test_keys_that_were_made_are_not_lost(admin, world):
    world.answers["credits", "/projects"] = ok({"id": 1, "key": "c"}, 201)
    world.answers["flags", "/projects"] = ok({"detail": "taken"}, 409)
    body = {"id": "loja", "services": ["credits", "flags"]}
    made = (await admin.ask("POST", "/apps", json=body)).json()
    assert made == {"credits": "c", "problem": "CONFLICT", "missing": "flags"}
    only = {"id": "loja", "services": ["flags"]}
    assert (await admin.ask("POST", "/apps", json=only)).status_code == 409


async def test_keys(admin, world):
    world.answers["credits", "/projects/loja/keys"] = ok({"id": 2, "key": "n"}, 201)
    made = await admin.ask("POST", "/apps/loja/credits/keys")
    assert made.json()["key"] == "n"
    world.answers["credits", "/projects/loja/keys/1/revoke"] = ok()
    gone = await admin.ask("POST", "/apps/loja/credits/keys/1/revoke")
    assert gone.status_code == 204
    assert world.asked[-1][3] == {"by": "arta:ada"}


async def test_changes_say_who_and_where(admin, world):
    rules = {"enabled": True, "changed_by": "someone else"}
    world.answers["flags", "/flags/emails"] = ok({"key": "emails"})
    await admin.ask("PUT", "/apps/gestao/flags/emails", json=rules)
    assert world.asked[-1][3]["changed_by"] == "Ada Admin"
    world.answers["credits", "/rules"] = ok({})
    body = {"allowance": 5, "changed_by": "someone else"}
    await admin.ask("PUT", "/apps/gestao/credits/rules", json=body)
    assert world.asked[-1][3] == {"allowance": 5, "changed_by": "arta:ada"}
    world.answers["credits", "/owners/a-b/gifts"] = ok()
    gift = await admin.ask(
        "POST", "/apps/gestao/credits/owners/a-b/gifts", json={"amount": 5}
    )
    assert gift.status_code == 204
    assert world.asked[-1][3] == {"amount": 5, "given_by": "arta:ada"}
    assert {headers["x-project"] for headers in world.headers} == {"gestao"}


async def test_deletes_a_feature(admin, world):
    path = "/apps/gestao/flags/old"
    # The browser asks first, as the site is in another address
    asked = await admin.client.options(
        path,
        headers={
            "Origin": "https://app.test",
            "Access-Control-Request-Method": "DELETE",
        },
    )
    assert asked.status_code == 200
    evil = await admin.ask("DELETE", path, "https://evil.com")
    assert evil.status_code == 403
    assert not world.asked

    world.answers["flags", "/flags/old"] = httpx.Response(204)
    assert (await admin.ask("DELETE", path)).status_code == 204
    assert world.asked == [("flags", "DELETE", "/flags/old", {})]
    assert world.headers[-1]["x-project"] == "gestao"
    world.answers["flags", "/flags/old"] = ok({"detail": "none"}, 404)
    assert (await admin.ask("DELETE", path)).status_code == 404


async def test_an_owner_comes_with_its_history(admin, world):
    world.answers["credits", "/owners/7"] = ok({"id": "7", "credits": 3})
    world.answers["credits", "/owners/7/history"] = ok([{"id": 1}])
    found = (await admin.ask("GET", "/apps/gestao/credits/owners/7")).json()
    assert (found["credits"], found["history"]) == (3, [{"id": 1}])


@pytest.mark.parametrize(
    "path",
    [
        "/apps/..%2F..%2Fprojects/flags",
        "/apps/Gestao/flags",
        "/apps/gestao/credits/owners/..",
        "/apps/gestao/credits/owners/..%2Frules",
        "/apps/gestao/credits/owners/a%2Fb",
        "/apps/gestao/credits/owners/a%00",
        "/apps/gestao/flags/..%2F..%2Frules/changes",
        "/apps/gestao/nothing/keys",
    ],
)
async def test_addresses_can_not_be_changed(admin, world, path):
    assert (await admin.ask("GET", path)).status_code in (404, 405, 422)
    assert not world.asked


async def test_what_the_service_refuses(admin, world):
    world.answers["credits", "/rules"] = ok({"detail": []}, 422)
    wrong = await admin.ask("PUT", "/apps/gestao/credits/rules", json={"a": 1})
    assert (wrong.status_code, wrong.json()["error"]["code"]) == (422, "WRONG_INPUT")


async def test_a_large_request(admin, world):
    body = {"users": ["a" * 1000] * 400}
    large = await admin.ask("PUT", "/apps/gestao/flags/x", json=body)
    assert large.status_code == 413
    assert not world.asked


async def test_headers(admin):
    seen = (await admin.ask("GET", "/me")).headers
    assert seen["cache-control"] == "no-store"
    assert seen["content-security-policy"].startswith("default-src 'none'")
    assert seen["access-control-allow-origin"] == "https://app.test"
    other = (await admin.ask("GET", "/me", "https://evil.com")).headers
    assert "access-control-allow-origin" not in other
