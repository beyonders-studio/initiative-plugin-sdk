"""What a plug-in's own FastAPI routes answer a refusal with (RFC 9457)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, field_validator
from starlette.testclient import TestClient

from initiative_plugin_sdk.web.problems import PROBLEM_JSON, answer_problems

app = FastAPI()
answer_problems(app)


class Item(BaseModel):
    name: str
    count: int = 0

    @field_validator("name")
    @classmethod
    def named(cls, name: str) -> str:
        if not name:
            raise ValueError("NAME_REQUIRED")
        return name


REFUSALS = {
    "code": HTTPException(404, "ITEM_NOT_FOUND"),
    "sentence": HTTPException(409, "Somebody else is counting it", {"Retry-After": "5"}),
    "members": HTTPException(403, {"code": "PLAN_LIMIT", "limit": 3}),  # type: ignore[arg-type]
    "crash": RuntimeError("the password is hunter2"),
}


@app.get("/refuse/{why}")
def refuse(why: str) -> None:
    raise REFUSALS[why]


@app.post("/items")
def add(item: Item, page: int = 1) -> None: ...


client = TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("why", "body"),
    [
        ("code", {"title": "Not Found", "status": 404, "code": "ITEM_NOT_FOUND"}),
        (
            "sentence",
            {"title": "Conflict", "status": 409, "detail": "Somebody else is counting it"},
        ),
        ("members", {"title": "Forbidden", "status": 403, "code": "PLAN_LIMIT", "limit": 3}),
        ("crash", {"title": "Internal Server Error", "status": 500}),
    ],
)
def test_a_refusal_is_the_standard_body(why: str, body: dict[str, object]) -> None:
    answer = client.get(f"/refuse/{why}")
    assert (answer.status_code, answer.json()) == (body["status"], body)
    assert answer.headers["content-type"] == PROBLEM_JSON
    assert answer.headers.get("retry-after") == ("5" if why == "sentence" else None)


def test_a_request_that_does_not_fit_names_each_field_and_never_its_value() -> None:
    answer = client.post("/items?page=hunter2", json={"name": "", "count": "hunter2"})
    body = answer.json()
    assert (answer.status_code, body["code"]) == (422, "NAME_REQUIRED")
    assert [{k: v for k, v in each.items() if k != "detail"} for each in body["errors"]] == [
        {"parameter": "page"},
        {"pointer": "#/name", "code": "NAME_REQUIRED"},
        {"pointer": "#/count"},
    ]
    assert "hunter2" not in answer.text
    assert client.post("/items", json={}).json()["code"] == "REQUEST_INVALID"


def test_a_route_nobody_has_is_the_standard_body_too() -> None:
    assert client.get("/nowhere").json() == {
        "title": "Not Found",
        "status": 404,
        "detail": "Not Found",
    }
