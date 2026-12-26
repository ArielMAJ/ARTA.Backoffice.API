"""
Who is logged in here. The browser only has a random text in a cookie that scripts can't
read, and Redis says in every request if it still works. Each person has one login: a
new one ends the one before.
"""

import json
import secrets
import time
from dataclasses import asdict, dataclass

from src.config.env import Config
from src.services.sso import Person
from src.utils import redis

IDLE, LONGEST = Config.IDLE_MINUTES * 60, Config.MAX_MINUTES * 60

# Checking and renewing are one operation, so that what ended doesn't come back
_CHECK = """
local text = redis.call('GET', KEYS[1])
if not text then return false end
local session = cjson.decode(text)
local left = session.began + tonumber(ARGV[2]) - tonumber(ARGV[1])
local current = redis.call('GET', 'backoffice:of:' .. session.id)
if left <= 0 or current ~= KEYS[1] then
  redis.call('DEL', KEYS[1])
  return current and current ~= KEYS[1] and 'replaced' or false
end
local wait = math.min(left, tonumber(ARGV[3]))
redis.call('EXPIRE', KEYS[1], wait)
redis.call('EXPIRE', 'backoffice:of:' .. session.id, wait)
return text
"""


class Replaced(Exception):
    """The same person logged in somewhere else."""


@dataclass(frozen=True)
class Session:
    id: str
    name: str
    began: int
    proved_at: int = 0
    """When this person last wrote the password"""


async def start(person: Person) -> str:
    """What goes in the cookie."""
    secret = secrets.token_urlsafe(32)
    session = Session(person.id, person.name, int(time.time()), person.proved_at)
    name, text = redis.place("session", secret), json.dumps(asdict(session))
    await redis.ask(lambda db: db.set(name, text, ex=IDLE))
    await redis.ask(lambda db: db.set(f"backoffice:of:{person.id}", name, ex=IDLE))
    return secret


async def check(secret: str) -> Session | None:
    if not secret:
        return None
    name, now = redis.place("session", secret), int(time.time())
    text = await redis.ask(lambda db: db.eval(_CHECK, 1, name, now, LONGEST, IDLE))
    if text == "replaced":
        raise Replaced
    return Session(**json.loads(text)) if text else None


async def end(secret: str) -> None:
    if secret:
        name = redis.place("session", secret)
        await redis.ask(lambda db: db.delete(name))
