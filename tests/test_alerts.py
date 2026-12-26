"""Which emails the owner gets, which ARTA.SSO keeps."""

import httpx
import pytest

from src.config.env import Config

OFF = {"signups": False}


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setattr(Config, "LOGINS_URL", "http://logins")
    monkeypatch.setattr(Config, "LOGINS_ADMIN_KEY", "logins-key")


@pytest.mark.parametrize("method", ["GET", "PUT"])
async def test_nothing_without_a_login(browser, world, method):
    assert (await browser().ask(method, "/alerts", json={})).status_code == 401
    assert not world.asked


async def test_shows_and_changes(admin, world):
    world.answers["logins", "/alerts"] = httpx.Response(200, json=OFF)
    assert (await admin.ask("GET", "/alerts")).json() == OFF
    changed = await admin.ask("PUT", "/alerts", json=OFF)
    assert changed.json() == OFF
    sent = {**OFF, "by": "arta:ada"}
    assert world.asked[-1] == ("logins", "PUT", "/alerts", sent)
    assert world.headers[-1]["api-key"] == "logins-key"


async def test_another_site_cant_change_them(admin, world):
    answer = await admin.ask("PUT", "/alerts", origin="https://bad.test", json=OFF)
    assert answer.status_code == 403
    assert not world.asked


async def test_says_when_they_arent_set(admin, world, monkeypatch):
    world.answers["logins", "/alerts"] = httpx.Response(404)
    old = await admin.ask("GET", "/alerts")
    monkeypatch.setattr(Config, "LOGINS_ADMIN_KEY", "")
    empty = await admin.ask("GET", "/alerts")
    for answer in (old, empty):
        assert answer.status_code == 503
        assert answer.json()["error"]["code"] == "ALERTS_NOT_SET"


@pytest.mark.parametrize(
    ("status", "code"), [(422, "WRONG_INPUT"), (401, "SERVICE_UNAVAILABLE")]
)
async def test_what_is_refused(admin, world, status, code):
    world.answers["logins", "/alerts"] = httpx.Response(status, json={})
    answer = await admin.ask("PUT", "/alerts", json=OFF)
    assert answer.json()["error"]["code"] == code


@pytest.mark.parametrize("wrong", [{}, {"signups": "maybe"}, {**OFF, "by": "arta:x"}])
async def test_only_on_or_off(admin, world, wrong):
    """And never who changed it, which the browser doesn't say."""
    assert (await admin.ask("PUT", "/alerts", json=wrong)).status_code == 422
    assert not world.asked


async def test_each_one_changes_alone(admin, world):
    world.answers["logins", "/alerts"] = httpx.Response(200, json={})
    await admin.ask("PUT", "/alerts", json={"limits": True})
    assert world.asked[-1][-1] == {"limits": True, "by": "arta:ada"}
