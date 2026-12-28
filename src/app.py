import logging
import sys

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from starlette.exceptions import HTTPException

from src.config.env import Config
from src.entrypoints import (
    alerts,
    apps,
    billing,
    companies,
    credits,
    flags,
    login,
    logins,
    monitoring,
    people,
)
from src.exceptions import errors
from src.middleware.protection import Protection

logger.remove()
# It would write the addresses, which have the ids of people
logging.getLogger("httpx").setLevel(logging.WARNING)
# `diagnose` would write the values of the variables, which can be keys
logger.add(sys.stderr, level=Config.LOG_LEVEL, diagnose=False, backtrace=False)

NEEDED = (
    "REDIS_URL",
    "SSO_URL",
    "SSO_CLIENT_SECRET",
    "ADMIN_IDS",
    "CREDITS_ADMIN_KEY",
    "FLAGS_ADMIN_KEY",
)


def get_app() -> FastAPI:
    app = FastAPI(
        title="ARTA Backoffice",
        version=Config.VERSION,
        openapi_url="/openapi.json" if Config.ENABLE_DOCS else None,
    )
    app.add_middleware(Protection)
    # Around everything, so that the app can read the refusals too
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[Config.APP_URL],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
        expose_headers=["Retry-After"],
        max_age=7200,
    )
    app.add_exception_handler(errors.ApiError, errors.on_api_error)
    app.add_exception_handler(RequestValidationError, errors.on_wrong_input)
    app.add_exception_handler(HTTPException, errors.on_http_error)
    parts = (
        monitoring,
        login,
        apps,
        flags,
        credits,
        billing,
        logins,
        alerts,
        people,
        companies,
    )
    for part in parts:
        app.include_router(part.router)
    for name in NEEDED:
        if not getattr(Config, name):
            logger.warning(f"{name} is missing")
    return app
