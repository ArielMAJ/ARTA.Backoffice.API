"""Everything that changes between one environment and another."""

import os


def _text(name: str, default: str = "") -> str:
    return os.getenv(name, "").strip() or default


def _list(name: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in _text(name).split(",") if part.strip())


def _is_on(name: str, default: bool = False) -> bool:
    return _text(name, str(default)).lower() == "true"


class Config:
    ENVIRONMENT = _text("ENVIRONMENT", "DEV")
    VERSION = "0.11.0"

    HOST = _text("APPLICATION_HOST", "127.0.0.1")
    PORT = int(_text("APPLICATION_PORT", "3000"))
    RELOAD = _is_on("RELOAD")
    LOG_LEVEL = _text("LOG_LEVEL", "INFO")
    ENABLE_DOCS = _is_on("ENABLE_DOCS")

    # Has the logins, and counts requests. Without it nobody gets in
    REDIS_URL = _text("REDIS_URL")

    # Where this API and its app are, as a browser sees them
    PUBLIC_URL = _text("PUBLIC_URL", "http://localhost:3000").rstrip("/")
    APP_URL = _text("APP_URL", "http://localhost:5173").rstrip("/")
    # The one that the proxy always replaces, such as x-real-ip on Vercel
    CLIENT_ADDRESS_HEADER = _text(
        "CLIENT_ADDRESS_HEADER", "x-real-ip" if os.getenv("VERCEL") else ""
    )
    LIMITS_MULTIPLIER = int(_text("LIMITS_MULTIPLIER", "1"))

    # The site of the ARTA account, where people log in, and this app in it
    SSO_URL = _text("ARTA_SSO_URL").rstrip("/")
    # As this server reaches it, when it isn't as a browser does
    SSO_INTERNAL_URL = _text("ARTA_SSO_INTERNAL_URL").rstrip("/") or SSO_URL
    SSO_CLIENT_ID = _text("ARTA_SSO_CLIENT_ID", "backoffice")
    SSO_CLIENT_SECRET = _text("ARTA_SSO_CLIENT_SECRET")
    SSO_BYPASS_SECRET = _text("ARTA_SSO_BYPASS_SECRET")
    # Ids of the ARTA accounts that can enter. Never emails, which can pass to others
    ADMIN_IDS = _list("ADMIN_IDS")

    IDLE_MINUTES = int(_text("SESSION_IDLE_MINUTES", "30"))
    MAX_MINUTES = int(_text("SESSION_MAX_MINUTES", "480"))

    # Each service, with a key of who takes care of all the projects
    CREDITS_URL = _text("ARTA_CREDITS_URL").rstrip("/")
    CREDITS_ADMIN_KEY = _text("ARTA_CREDITS_ADMIN_KEY")
    CREDITS_BYPASS_SECRET = _text("ARTA_CREDITS_BYPASS_SECRET")
    # The plans and the payments. Without its key they don't appear
    BILLING_URL = _text("ARTA_BILLING_URL").rstrip("/")
    BILLING_ADMIN_KEY = _text("ARTA_BILLING_ADMIN_KEY")
    BILLING_BYPASS_SECRET = _text("ARTA_BILLING_BYPASS_SECRET")
    # The API of ARTA.SSO, where the apps and their logins are
    LOGINS_URL = _text("ARTA_SSO_API_URL").rstrip("/")
    LOGINS_ADMIN_KEY = _text("ARTA_SSO_ADMIN_KEY")
    LOGINS_BYPASS_SECRET = _text("ARTA_SSO_API_BYPASS_SECRET")
    FLAGS_URL = _text("ARTA_FLAGS_URL").rstrip("/")
    FLAGS_ADMIN_KEY = _text("ARTA_FLAGS_ADMIN_KEY")
    FLAGS_BYPASS_SECRET = _text("ARTA_FLAGS_BYPASS_SECRET")

    # An app that has something of its own to take care of: its companies and its AI
    GESTAO_ID = _text("GESTAO_ID", "gestao")
    GESTAO_URL = _text("GESTAO_API_URL").rstrip("/")
    GESTAO_ADMIN_KEY = _text("GESTAO_ADMIN_KEY")
    GESTAO_BYPASS_SECRET = _text("GESTAO_BYPASS_SECRET")
