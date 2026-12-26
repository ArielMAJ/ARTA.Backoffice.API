"""
The login with the ARTA account, by OpenID Connect: authorization code, PKCE, `state`
for the browser that began it, and `nonce` for the answer that was asked.
"""

import json
import secrets
import time
from base64 import urlsafe_b64encode
from dataclasses import dataclass
from hashlib import sha256
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from loguru import logger

from src.config.env import Config
from src.services import http
from src.utils import redis

WAIT_SECONDS = 60 * 60
"""For the person to log in there, and confirm the email if it is a new account"""
LEEWAY_SECONDS = 30
"""Between the clock there and the one here"""
ALGORITHMS = ("ES256", "RS256")
CALLBACK = "/login/arta"


class LoginFailed(Exception):
    """The person can only begin again. Why goes to the log."""


@dataclass(frozen=True)
class Person:
    id: str
    """It never changes, and is of nobody else"""
    name: str
    proved_at: int = 0
    """When the password was written there, in seconds"""


@dataclass(frozen=True)
class Beginning:
    url: str
    """Where the person goes"""
    browser: str
    """Goes in a cookie. Only the browser that has it can finish"""


async def begin(return_to: str, again: bool = False) -> Beginning:
    """With `again`, the password is asked even to who is logged in there."""
    state, nonce, browser = (secrets.token_urlsafe(32) for _ in range(3))
    verifier = secrets.token_urlsafe(48)
    kept = {
        "browser": sha256(browser.encode()).hexdigest(),
        "nonce": nonce,
        "verifier": verifier,
        "return_to": return_to,
        "after": int(time.time()) if again else 0,
    }
    name, text = redis.place("begun", state), json.dumps(kept)
    await redis.ask(lambda db: db.set(name, text, ex=WAIT_SECONDS))
    challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=")
    query = {
        "client_id": Config.SSO_CLIENT_ID,
        "redirect_uri": Config.PUBLIC_URL + CALLBACK,
        "response_type": "code",
        "scope": "openid profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge.decode(),
        "code_challenge_method": "S256",
        # A login there from days ago isn't enough to change every app
        "max_age": Config.MAX_MINUTES * 60,
        **({"prompt": "login"} if again else {}),
    }
    return Beginning(f"{Config.SSO_URL}/oauth/authorize?{urlencode(query)}", browser)


async def finish(
    state: str, code: str, issuer: str, browser: str
) -> tuple[Person, str]:
    """Who the person is, and where they were going."""
    if not state or not code or not browser:
        raise LoginFailed("something is missing")
    # It works once, also when it fails
    name = redis.place("begun", state)
    text = await redis.ask(lambda db: db.getdel(name))
    if not text:
        raise LoginFailed("nobody began it, or it was used")
    kept = json.loads(text)
    if not secrets.compare_digest(
        sha256(browser.encode()).hexdigest(), kept["browser"]
    ):
        raise LoginFailed("it began in another browser")
    if issuer != Config.SSO_URL:
        raise LoginFailed("it came from another login")
    tokens = await _exchange(code, kept["verifier"])
    claims = await _check(str(tokens.get("id_token", "")), kept["nonce"])
    proved_at = int(claims.get("auth_time") or 0)
    # The address can be changed on the way there, to not ask for the password
    if proved_at < kept["after"] - LEEWAY_SECONDS:
        raise LoginFailed("the password was not asked again")
    name = str(claims.get("name") or "")[:255]
    person = Person(claims["sub"], name, proved_at)
    return person, kept["return_to"]


async def _exchange(code: str, verifier: str) -> dict[str, Any]:
    try:
        response = await http.client.post(
            f"{Config.SSO_INTERNAL_URL}/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": Config.PUBLIC_URL + CALLBACK,
                "code_verifier": verifier,
            },
            auth=(Config.SSO_CLIENT_ID, Config.SSO_CLIENT_SECRET),
            headers=http.bypass(Config.SSO_BYPASS_SECRET),
        )
        if not response.is_success:
            raise LoginFailed(f"the code was refused with {response.status_code}")
        return response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise LoginFailed(f"no answer: {type(error).__name__}") from None


async def _check(id_token: str, nonce: str) -> dict[str, Any]:
    try:
        response = await http.client.get(
            f"{Config.SSO_INTERNAL_URL}/oauth/keys",
            headers=http.bypass(Config.SSO_BYPASS_SECRET),
        )
        keys = jwt.PyJWKSet.from_dict(response.raise_for_status().json())
        header = jwt.get_unverified_header(id_token)
        # Never the algorithm that the token chooses by itself
        if header.get("alg") not in ALGORITHMS:
            raise LoginFailed("the signature has another algorithm")
        claims = jwt.decode(
            id_token,
            keys[header.get("kid", "")].key,
            algorithms=[header["alg"]],
            audience=Config.SSO_CLIENT_ID,
            issuer=Config.SSO_URL,
            leeway=LEEWAY_SECONDS,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "nonce"]},
        )
    except (httpx.HTTPError, ValueError, KeyError, jwt.PyJWTError) as error:
        raise LoginFailed(f"the token is wrong: {type(error).__name__}") from None
    if not secrets.compare_digest(str(claims["nonce"]), nonce):
        raise LoginFailed("the token is of another login")
    return claims


def log_failure(error: LoginFailed) -> None:
    logger.warning(f"Login failed: {error}")
