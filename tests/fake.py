"""A Hostinger API in memory: `Fake` answers the routes the provider calls and records every request, `plug` puts it behind an `httpx.MockTransport`."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from unittest import mock
from urllib import parse

import httpx

Handler = Callable[[dict[str, Any], dict[str, str]], tuple[int, Any]]


class Fake:
    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], Handler] = {}
        self.calls: list[dict[str, Any]] = []

    def on(self, method: str, path: str, status: int = 200, payload: Any = None):
        self.routes[(method, path)] = lambda body, query: (status, payload)

    def handle(self, method: str, path: str, handler: Handler) -> None:
        self.routes[(method, path)] = handler

    def called(self, method: str, path: str) -> list[dict[str, Any]]:
        return [c for c in self.calls if (c["method"], c["path"]) == (method, path)]

    def respond(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        query = dict(parse.parse_qsl(request.url.query.decode()))
        body = json.loads(request.content) if request.content else None
        self.calls.append(
            {
                "method": method,
                "path": path,
                "query": query,
                "body": body,
                "headers": {k.lower(): v for k, v in request.headers.items()},
            }
        )
        handler = self.routes.get((method, path))

        if handler is None:
            raise AssertionError(f"unexpected {method} {path}")

        status, payload = handler(body, query)

        if payload is None:
            return httpx.Response(status)

        return httpx.Response(status, json=payload)


REAL_CLIENT = httpx.Client


@contextmanager
def plug_transport(
    handler: Callable[[httpx.Request], httpx.Response],
) -> Iterator[None]:
    def build(*args: Any, **kwargs: Any) -> httpx.Client:
        return REAL_CLIENT(*args, transport=httpx.MockTransport(handler), **kwargs)

    with mock.patch.object(httpx, "Client", build):
        yield


@contextmanager
def plug(fake: Fake) -> Iterator[Fake]:
    with plug_transport(fake.respond):
        yield fake
