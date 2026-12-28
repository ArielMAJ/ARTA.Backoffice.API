"""What an app sells. The rules are of ARTA.Billing, and here is who can change them."""

import httpx
import pytest

from src.config.env import Config
from tests.test_apps import PROJECT, ok

URL = "/apps/gestao/billing"
COUPON = "7d6b1f0e-7a53-4a3c-9a0a-0f5f7c1f5b11"


@pytest.fixture(autouse=True)
def billing(monkeypatch):
    for name, value in (("URL", "http://billing"), ("ADMIN_KEY", "billing-key")):
        monkeypatch.setattr(Config, f"BILLING_{name}", value)


async def test_nothing_without_a_login(browser, world):
    one = browser()
    for method, path in (
        ("GET", "/offer"),
        ("PUT", "/offer"),
        ("GET", "/coupons"),
        ("POST", "/coupons"),
        ("POST", f"/coupons/{COUPON}/disable"),
        ("GET", "/subscribers"),
        ("GET", "/overview"),
        ("GET", "/trials"),
    ):
        assert (await one.ask(method, URL + path, json={})).status_code == 401, path
    assert not world.asked


async def test_only_appears_with_its_key(admin, world, monkeypatch):
    world.answers["billing", "/projects"] = ok([{"id": "gestao", **PROJECT}])
    found = (await admin.ask("GET", "/apps")).json()
    assert "billing" in found["services"] and found["apps"][0]["billing"]
    monkeypatch.setattr(Config, "BILLING_ADMIN_KEY", "")
    assert "billing" not in (await admin.ask("GET", "/apps")).json()["services"]


async def test_says_who_changed_what(admin, world):
    world.answers["billing", "/offer"] = ok({"number": 2})
    offer = {"mode": "on", "number": 1, "changed_by": "someone else"}
    assert (await admin.ask("PUT", f"{URL}/offer", json=offer)).status_code == 200
    assert world.asked[-1][3] == {**offer, "changed_by": "arta:ada"}
    world.answers["billing", "/coupons"] = ok({"id": COUPON}, 201)
    coupon = {"code": "NATAL20", "created_by": "someone else"}
    assert (await admin.ask("POST", f"{URL}/coupons", json=coupon)).status_code == 201
    assert world.asked[-1][3]["created_by"] == "arta:ada"
    path = f"/coupons/{COUPON}/disable"
    world.answers["billing", path] = ok()
    assert (await admin.ask("POST", URL + path)).status_code == 204
    last = world.headers[-1]
    assert (last["api-key"], last["x-project"]) == ("billing-key", "gestao")


async def test_prices_need_the_password_again(browser, world):
    one = browser()
    asked = await one.begin()
    world.answers["billing", "/offer"] = ok({"number": 1})
    # The cookie is new, and the password was written a long time ago
    one.who(asked, auth_time=1_700_000_000)
    await one.come_back(asked["state"])
    assert (await one.ask("GET", f"{URL}/offer")).status_code == 200
    for method, path in (("PUT", "/offer"), ("POST", "/coupons")):
        refused = await one.ask(method, URL + path, json={})
        assert refused.json()["error"]["code"] == "PASSWORD_AGAIN"


@pytest.mark.parametrize(
    ("status", "code", "answer"),
    [
        (409, "CHANGED_MEANWHILE", (409, "CHANGED_MEANWHILE")),
        (409, "WHATEVER", (409, "CONFLICT")),
        (422, "ONE_FREE_PLAN", (422, "ONE_FREE_PLAN")),
        (422, "SECRET", (422, "WRONG_INPUT")),
        (500, "UNEXPECTED", (503, "SERVICE_UNAVAILABLE")),
    ],
)
async def test_what_is_refused(admin, world, status, code, answer):
    said = httpx.Response(status, json={"error": {"code": code}})
    world.answers["billing", "/offer"] = said
    refused = await admin.ask("PUT", f"{URL}/offer", json={})
    assert (refused.status_code, refused.json()["error"]["code"]) == answer


async def test_who_pays(admin, world):
    world.answers["billing", "/subscribers"] = ok([{"owner": "c-1"}])
    found = await admin.ask("GET", f"{URL}/subscribers?search=c-1&offset=50")
    assert found.json() == [{"owner": "c-1"}]
    asked = world.queries["billing", "/subscribers"]
    assert asked == {"search": ["c-1"], "offset": ["50"], "limit": ["50"]}
    world.answers["billing", "/overview"] = ok({"trials": 1})
    assert (await admin.ask("GET", f"{URL}/overview")).json() == {"trials": 1}


async def test_its_keys_have_other_ids(admin, world):
    path = f"/projects/gestao/keys/{COUPON}/revoke"
    world.answers["billing", path] = ok()
    gone = await admin.ask("POST", f"/apps/gestao/billing/keys/{COUPON}/revoke")
    assert gone.status_code == 204
    wrong = await admin.ask("POST", "/apps/gestao/billing/keys/..%2Fx/revoke")
    assert wrong.status_code in (404, 422)


async def test_who_may_be_the_same_person_has_a_name(admin, world, monkeypatch):
    monkeypatch.setattr(Config, "GESTAO_URL", "http://gestao")
    monkeypatch.setattr(Config, "GESTAO_ADMIN_KEY", "gestao-key")
    known, gone = COUPON, "7d6b1f0e-7a53-4a3c-9a0a-0f5f7c1f5b12"
    alike = [{"owners": [known, gone, "not-an-id"], "began_at": []}]
    world.answers["billing", "/trials"] = ok({"refused": {"card": 2}, "alike": alike})
    company = f"/admin/companies/{known}"
    world.answers["gestao", company] = ok({"name": "Guincho Boa Viagem"})
    world.answers["gestao", f"/admin/companies/{gone}"] = httpx.Response(404, json={})
    found = await admin.ask("GET", f"{URL}/trials")
    assert found.json() == {
        "refused": {"card": 2},
        "alike": alike,
        "names": {known: "Guincho Boa Viagem"},
    }
