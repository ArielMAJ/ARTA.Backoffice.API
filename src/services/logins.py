"""How people log in to each app. ARTA.SSO checks what is written."""

from src.config.env import Config
from src.exceptions.errors import Conflict
from src.services.sso import CALLBACK


def protect(app: str) -> None:
    """
    People enter here with one of these apps. Without it nobody could come back to fix
    it, so what would stop it isn't done from here.
    """
    if app == Config.SSO_CLIENT_ID:
        raise Conflict(code="OWN_APP")


def check(app: str, methods: list[str], redirects: list[str], enters: str) -> None:
    comes_back = "arta" in methods and Config.PUBLIC_URL + CALLBACK in redirects
    # Who enters here is in the settings of this server
    if not comes_back or enters != "everyone":
        protect(app)
