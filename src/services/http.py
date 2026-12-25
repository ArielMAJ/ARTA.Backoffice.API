"""One client for each process, to use the same connections again."""

import httpx

client = httpx.AsyncClient(
    # Tries again only when it couldn't connect
    transport=httpx.AsyncHTTPTransport(retries=2),
    timeout=15,
)


def bypass(secret: str) -> dict[str, str]:
    """Opens the protection of Vercel, when it is in front of the service."""
    return {"x-vercel-protection-bypass": secret} if secret else {}
