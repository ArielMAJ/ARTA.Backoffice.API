"""How many times each thing can be done, counted in one operation in Redis."""

from hashlib import sha256
from ipaddress import ip_address, ip_network

from fastapi import Request

from src.config.env import Config
from src.exceptions.errors import TooMany
from src.utils import redis

MINUTE, HOUR = 60, 3600

LIMITS: dict[str, tuple[int, int]] = {
    "address": (600, MINUTE),
    "login": (30, 15 * MINUTE),
    "change": (120, MINUTE),
    # Each one opens a service to whoever has it
    "key": (20, HOUR),
    # Emails that the person receives
    "email": (30, HOUR),
}

_COUNT = """
local used = redis.call('INCR', KEYS[1])
if used == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {used, redis.call('TTL', KEYS[1])}
"""


async def consume(limit: str, key: object) -> None:
    """Counts one use, and refuses it when there were too many."""
    times, seconds = LIMITS[limit]
    who = sha256(str(key).encode()).hexdigest()[:32]
    name = f"backoffice:{limit}:{who}"
    # It is the script of Redis above, not Python
    used, wait = await redis.ask(lambda db: db.eval(_COUNT, 1, name, seconds))
    if used > times * Config.LIMITS_MULTIPLIER:
        raise TooMany(max(wait, 1))


def address_of(request: Request) -> str:
    header = Config.CLIENT_ADDRESS_HEADER
    address = (request.headers.get(header) if header else None) or (
        request.client.host if request.client else "unknown"
    )
    try:
        known = ip_address(address)
    except ValueError:
        return "unknown"
    # One connection usually owns a whole /64 of IPv6
    if known.version == 6 and not known.ipv4_mapped:
        return str(ip_network(f"{known}/64", strict=False).network_address)
    return str(known)
