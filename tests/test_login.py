from base64 import urlsafe_b64encode
from hashlib import sha256

import pytest

from src.config.env import Config
from src.utils import redis
from tests.conftest import OTHER_KEY


async def test_logs_in_with_the_arta_account(browser, world):
    one = browser()
    assert (await one.ask("GET", "/me")).status_code == 401
    asked = await one.begin("/apps/gestao")
    assert asked["redirect_uri"] == "https://api.test/login/arta"
    assert (asked["scope"], asked["code_challenge_method"]) == (
        "openid profile",
        "S256",
    )
    one.who(asked)
    assert await one.come_back(asked["state"]) == "https://app.test/apps/gestao"
    digest = sha256(world.exchanged["code_verifier"].encode()).digest()
    assert urlsafe_b64encode(digest).decode().rstrip("=") == asked["code_challenge"]
    me = (await one.ask("GET", "/me")).json()
    assert me == {"id": "ada", "name": "Ada Admin", "sso_url": "https://sso.test"}


async def test_the_cookie_can_not_be_read_or_sent_elsewhere(browser):
    one = browser()
    asked = await one.begin()
    one.who(asked)
    query = {"state": asked["state"], "code": "good", "iss": "https://sso.test"}
    back = await one.client.get("/login/arta", params=query)
    [cookie] = [
        one
        for one in back.headers.get_list("set-cookie")
        if one.startswith("__Host-session=")
    ]
    for part in ("HttpOnly", "Secure", "Path=/", "SameSite=lax"):
        assert part in cookie
    # Nothing in Redis opens it
    names = await redis.ask(lambda db: db.keys("backoffice:session:*"))
    secret = cookie.split("=")[1].split(";")[0]
    assert names and not any(secret in name for name in names)


async def test_who_is_not_an_admin_only_sees_their_id(browser):
    one = browser()
    where = await one.log_in("stranger")
    assert where == "https://app.test/login#problem=NOT_ADMIN&id=stranger"
    assert (await one.ask("GET", "/apps")).status_code == 401


async def test_who_is_taken_out_leaves_at_once(admin, monkeypatch):
    assert (await admin.ask("GET", "/me")).status_code == 200
    monkeypatch.setattr(Config, "ADMIN_IDS", ("ana",))
    assert (await admin.ask("GET", "/me")).status_code == 401


@pytest.mark.parametrize(
    "page", ["//evil.com", "https://evil.com", "/\\evil.com", "/a?b=c", "/../x", "a"]
)
async def test_the_login_sends_nobody_to_another_site(browser, page):
    assert await browser().log_in(page=page) == "https://app.test/"


FAILED = "https://app.test/login#problem=LOGIN_FAILED"


async def test_a_login_that_another_browser_began(browser):
    """Someone sends their own half-finished login to an admin, or steals the answer."""
    one, other = browser(), browser()
    asked = await one.begin()
    one.who(asked)
    await other.begin()
    assert await other.come_back(asked["state"]) == FAILED
    # And it doesn't work anymore for who began it
    assert await one.come_back(asked["state"]) == FAILED


async def test_an_answer_works_once(browser):
    one = browser()
    asked = await one.begin()
    one.who(asked)
    assert await one.come_back(asked["state"]) == "https://app.test/"
    assert await one.come_back(asked["state"]) == FAILED


@pytest.mark.parametrize(
    "query",
    [
        {"code": "bad"},
        {"code": ""},
        {"state": "invented"},
        {"state": ""},
        {"iss": "https://evil.com"},
        {"iss": ""},
    ],
)
async def test_answers_that_are_wrong(browser, query):
    one = browser()
    asked = await one.begin()
    one.who(asked)
    assert await one.come_back(**{"state": asked["state"], **query}) == FAILED


@pytest.mark.parametrize(
    "claims",
    [
        {"aud": "gestao"},
        {"iss": "https://evil.com"},
        {"exp": 1},
        {"nonce": "of another login"},
        {"nonce": None},
    ],
)
async def test_a_token_that_is_not_for_this(browser, claims):
    one = browser()
    asked = await one.begin()
    one.who(asked, **claims)
    assert await one.come_back(asked["state"]) == FAILED


async def test_a_token_that_someone_else_signed(browser, world):
    for change in ({"signs": OTHER_KEY}, {"algorithm": "HS256"}):
        one = browser()
        asked = await one.begin()
        one.who(asked)
        for name, value in change.items():
            setattr(world, name, value)
        assert await one.come_back(asked["state"]) == FAILED


async def test_logging_out_ends_it_here_too(admin):
    old = dict(admin.client.cookies)
    assert (await admin.ask("POST", "/logout")).status_code == 204
    admin.client.cookies.update(old)
    assert (await admin.ask("GET", "/me")).status_code == 401


async def test_a_new_login_ends_the_other(admin, browser):
    other = browser()
    await other.log_in()
    ended = await admin.ask("GET", "/me")
    assert (ended.status_code, ended.json()["error"]["code"]) == (401, "REPLACED")
    assert (await other.ask("GET", "/me")).status_code == 200
    # Someone else isn't disturbed
    third = browser()
    await third.log_in("ana")
    assert (await other.ask("GET", "/me")).status_code == 200


async def test_a_login_ends_after_a_time_even_if_used(admin, monkeypatch):
    now = 10**10
    monkeypatch.setattr("src.services.session.time.time", lambda: now)
    assert (await admin.ask("GET", "/me")).status_code == 401


async def test_without_redis_nobody_gets_in(admin, monkeypatch):
    monkeypatch.setattr(redis, "client", None)
    assert (await admin.ask("GET", "/me")).status_code == 503
    assert (await admin.ask("GET", "/ready")).status_code == 503
    assert (await admin.ask("GET", "/health")).status_code == 200


async def test_too_many_logins_from_one_address(browser, monkeypatch):
    monkeypatch.setattr(
        "src.utils.rate_limits.LIMITS", {"address": (99, 60), "login": (2, 60)}
    )
    one = browser()
    codes = [(await one.client.get("/login")).status_code for _ in range(3)]
    assert codes == [303, 303, 429]
