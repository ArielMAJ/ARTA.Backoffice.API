"""Tests need Redis, and use its database 9: `make up check`. The ARTA services are played
by the fakes here, which answer what the real ones do."""

import json
import os
import re
import time
from collections.abc import Callable
from html import unescape
from urllib.parse import parse_qs, urlsplit

os.environ |= {
    "ENVIRONMENT": "TEST",
    "REDIS_URL": os.getenv("REDIS_TEST_URL", "redis://localhost:6379/9"),
    "PUBLIC_URL": "https://api.test",
    "APP_URL": "https://app.test",
    "ARTA_SSO_URL": "https://sso.test",
    "ARTA_SSO_INTERNAL_URL": "http://sso",
    "ARTA_SSO_CLIENT_SECRET": "secret",
    "ADMIN_IDS": "ada, ana",
    "ARTA_CREDITS_URL": "http://credits",
    "ARTA_CREDITS_ADMIN_KEY": "credits-key",
    "ARTA_FLAGS_URL": "http://flags",
    "ARTA_FLAGS_ADMIN_KEY": "flags-key",
}

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from src.app import get_app
from src.services import http
from src.utils import redis

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class World:
    """The other services, and what was asked of them."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str, str, dict]] = []
        self.headers: list[httpx.Headers] = []
        self.answers: dict[tuple[str, str], httpx.Response | Exception | Callable] = {}
        self.queries: dict[tuple[str, str], dict[str, list[str]]] = {}
        self.claims: dict = {}
        self.signs = KEY
        self.algorithm = "RS256"
        self.exchanged: dict = {}

    def answer(self, request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        if host == "sso":
            return self._sso(request)
        body = json.loads(request.content) if request.content else {}
        self.asked.append((host, request.method, path, body))
        self.headers.append(request.headers)
        found = self.answers.get((host, path), httpx.Response(200, json=[]))
        if request.url.query:
            self.queries[host, path] = parse_qs(request.url.query.decode())
        if isinstance(found, Exception):
            raise found
        if callable(found):
            return found(request)
        return found

    def _sso(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/keys":
            public = jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True)
            return httpx.Response(200, json={"keys": [{**public, "kid": "one"}]})
        self.exchanged = {
            k: v[0] for k, v in parse_qs(request.content.decode()).items()
        }
        if self.exchanged["code"] != "good":
            return httpx.Response(400, json={"error": "invalid_grant"})
        key = self.signs if self.algorithm == "RS256" else "s" * 32
        token = jwt.encode(self.claims, key, self.algorithm, headers={"kid": "one"})
        return httpx.Response(200, json={"id_token": token})


@pytest.fixture
async def world(monkeypatch) -> World:
    world = World()
    fake = httpx.AsyncClient(transport=httpx.MockTransport(world.answer))
    monkeypatch.setattr(http, "client", fake)
    await redis.ask(lambda db: db.flushdb())
    return world


@pytest.fixture(scope="session")
def app():
    return get_app()


class Browser:
    """Keeps the cookies, as a person's would."""

    def __init__(self, app, world: World) -> None:
        self.world = world
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app, raise_app_exceptions=False),
            base_url="https://api.test",
        )

    async def begin(self, page: str = "/", again: bool = False) -> dict[str, str]:
        """What the ARTA account receives."""
        sent = await self.client.get(
            "/login", params={"return_to": page, "again": again}
        )
        assert sent.status_code == 303
        where = urlsplit(sent.headers["location"])
        assert (where.netloc, where.path) == ("sso.test", "/oauth/authorize")
        return {name: values[0] for name, values in parse_qs(where.query).items()}

    def who(self, asked: dict[str, str], id: str = "ada", **claims) -> None:
        """What the ARTA account will say."""
        now = int(time.time())
        self.world.claims = {
            "iss": "https://sso.test",
            "aud": "backoffice",
            "iat": now,
            "exp": now + 600,
            "sub": id,
            "name": "Ada Admin",
            "nonce": asked["nonce"],
            "auth_time": now,
            **claims,
        }

    async def come_back(self, state: str, code: str = "good", **more) -> str:
        """Where the person ends."""
        query = {"state": state, "code": code, "iss": "https://sso.test", **more}
        back = await self.client.get("/login/arta", params=query)
        assert back.status_code == 200
        return unescape(re.search(r"url=([^\"]+)", back.text)[1])

    async def log_in(self, id: str = "ada", page: str = "/") -> str:
        asked = await self.begin(page)
        self.who(asked, id)
        return await self.come_back(asked["state"])

    async def ask(self, method: str, path: str, origin="https://app.test", **more):
        headers = {"Origin": origin} if origin else {}
        return await self.client.request(method, path, headers=headers, **more)


@pytest.fixture
def browser(app, world):
    return lambda: Browser(app, world)


@pytest.fixture
async def admin(browser) -> Browser:
    one = browser()
    assert await one.log_in() == "https://app.test/"
    return one
