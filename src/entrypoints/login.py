import re
from html import escape
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel

from src.config.env import Config
from src.services import session, sso
from src.services.access import (
    BROWSER,
    SESSION,
    CurrentAdmin,
    delete_cookie,
    set_cookie,
)
from src.utils.rate_limits import address_of, consume

router = APIRouter(tags=["Login"])

PAGE = re.compile(r"(/[A-Za-z0-9_-]+)*/?")
"""Only pages of the app, or the login would send people to other sites"""

Text = Annotated[str, Query(max_length=2000)]


def _to_app(page: str) -> HTMLResponse:
    """
    A page that opens the app. A redirect would still be part of the form of the ARTA
    account, and browsers only let that form end in this address, not in another one.
    """
    address = escape(Config.APP_URL + page)
    return HTMLResponse(
        "<!doctype html><title>ARTA</title>"
        f'<meta http-equiv="refresh" content="0;url={address}">'
        f'<a href="{address}">ARTA Backoffice</a>'
    )


@router.get("/login")
async def begin(
    request: Request, return_to: Text = "/", again: bool = False
) -> RedirectResponse:
    """Sends the person to the ARTA account, which can ask for the password again."""
    await consume("login", address_of(request))
    beginning = await sso.begin(return_to if PAGE.fullmatch(return_to) else "/", again)
    response = RedirectResponse(beginning.url, 303)
    set_cookie(response, BROWSER, beginning.browser, sso.WAIT_SECONDS)
    return response


@router.get(sso.CALLBACK, response_class=HTMLResponse)
async def finish(
    request: Request, state: Text = "", code: Text = "", iss: Text = ""
) -> HTMLResponse:
    """Where the person comes back to."""
    await consume("login", address_of(request))
    try:
        browser = request.cookies.get(BROWSER, "")
        person, return_to = await sso.finish(state, code, iss, browser)
    except sso.LoginFailed as error:
        sso.log_failure(error)
        response = _to_app("/login#problem=LOGIN_FAILED")
        delete_cookie(response, BROWSER)
        return response
    if person.id in Config.ADMIN_IDS:
        response = _to_app(return_to)
        set_cookie(response, SESSION, await session.start(person), session.LONGEST)
    else:
        # With the id, which is what goes in the settings to let someone in
        response = _to_app(f"/login#problem=NOT_ADMIN&id={quote(person.id)}")
    delete_cookie(response, BROWSER)
    return response


class Me(BaseModel):
    id: str
    name: str
    sso_url: str
    """Where the types of login and the keys of each app are"""


@router.get("/me")
async def me(admin: CurrentAdmin) -> Me:
    return Me(id=admin.id, name=admin.name, sso_url=Config.SSO_URL)


@router.post("/logout", status_code=204)
async def log_out(request: Request, response: Response, _: CurrentAdmin) -> None:
    await session.end(request.cookies.get(SESSION, ""))
    delete_cookie(response, SESSION)
