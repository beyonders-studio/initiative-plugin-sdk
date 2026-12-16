"""The body a refusal is answered with: RFC 9457's problem details.

Sent as ``application/problem+json``: ``title`` (the status's own name) and
``status``, then ``code`` for programs to read, ``detail`` for people, and
whatever else that one refusal adds.

A FastAPI app answers every refusal this way once :func:`answer_problems` has
been called on it. Its routes raise ``HTTPException`` as they do without it.
"""

from __future__ import annotations

from collections.abc import Mapping
from http import HTTPStatus
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse

if TYPE_CHECKING:
    from fastapi import FastAPI

PROBLEM_JSON = "application/problem+json"
#: The code of a request that does not fit its route.
REQUEST_INVALID = "REQUEST_INVALID"


def problem(
    status: int,
    code: str | None = None,
    detail: str | None = None,
    *,
    headers: Mapping[str, str] | None = None,
    **members: Any,
) -> JSONResponse:
    """The answer to a refused request, without the ``code`` or ``detail`` it
    has none of. ``members`` go in as they are."""
    said = {"detail": detail, "code": code}
    return JSONResponse(
        {
            "title": HTTPStatus(status).phrase,
            "status": status,
            **{name: value for name, value in said.items() if value is not None},
            **members,
        },
        status_code=status,
        headers=dict(headers) if headers else None,
        media_type=PROBLEM_JSON,
    )


def _is_code(detail: object) -> bool:
    return isinstance(detail, str) and detail.isidentifier() and detail.isupper()


def _invalid(error: Mapping[str, Any]) -> dict[str, str]:
    """One field a request got wrong: what is wrong with it and where it is,
    never the value sent."""
    raised = error.get("ctx", {}).get("error")
    said = str(raised) if isinstance(raised, ValueError) else str(error["msg"])
    where, *path = error["loc"]
    if where in ("query", "path", "header", "cookie"):
        place = {"parameter": str(path[0]) if path else str(where)}
    else:
        steps = (str(key).replace("~", "~0").replace("/", "~1") for key in path)
        place = {"pointer": "#" + "".join(f"/{quote(step)}" for step in steps)}
    return {"detail": said, **place, **({"code": said} if _is_code(said) else {})}


def answer_problems(app: FastAPI) -> None:
    """Answer ``app``'s refusals as problem details.

    An ``HTTPException``'s ``detail`` is the code where it is written as one
    (``NOT_FOUND``) and the sentence where it is not. A mapping holds the
    members themselves, ``code`` and ``detail`` among them. A request that does
    not fit its route lists each field at fault under ``errors``, its own code
    the first a validator raised. Anything unhandled is a 500 that names no
    cause.
    """
    from fastapi.exceptions import RequestValidationError

    async def refused(_request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, HTTPException)
        detail: object = error.detail
        if isinstance(detail, Mapping):
            members = {str(name): value for name, value in detail.items()}
        elif _is_code(detail):
            members = {"code": detail}
        else:
            members = {"detail": detail}
        return problem(error.status_code, headers=error.headers, **members)

    async def misfit(_request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, RequestValidationError)
        errors = [_invalid(each) for each in error.errors()]
        code = next((each["code"] for each in errors if "code" in each), REQUEST_INVALID)
        return problem(422, code, errors=errors)

    async def failed(_request: Request, _error: Exception) -> JSONResponse:
        return problem(500)

    app.add_exception_handler(HTTPException, refused)
    app.add_exception_handler(RequestValidationError, misfit)
    app.add_exception_handler(Exception, failed)
