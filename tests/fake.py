"""A Hostinger API in memory: `Fake` answers the routes the provider calls and records every request, `plug` puts it behind `urllib.request.urlopen`."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from io import BytesIO
from typing import Any
from unittest import mock
from urllib import error, parse

Handler = Callable[[dict[str, Any], dict[str, str]], tuple[int, Any]]


class Reply:
    def __init__(self, status: int, payload: Any) -> None:
        self.status = status
        self.raw = b"" if payload is None else json.dumps(payload).encode()

    def read(self) -> bytes:
        return self.raw

    def __enter__(self) -> "Reply":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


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

    def urlopen(self, req: Any, timeout: float = 0) -> Reply:
        url = req.full_url.split("?")[0].removeprefix(
            "https://developers.hostinger.com"
        )
        query = dict(parse.parse_qsl(req.full_url.partition("?")[2]))
        body = json.loads(req.data) if req.data else None
        self.calls.append(
            {
                "method": req.get_method(),
                "path": url,
                "query": query,
                "body": body,
                "headers": {k.lower(): v for k, v in req.header_items()},
            }
        )
        handler = self.routes.get((req.get_method(), url))

        if handler is None:
            raise AssertionError(f"unexpected {req.get_method()} {url}")

        status, payload = handler(body, query)

        if status >= 400:
            raise error.HTTPError(
                req.full_url,
                status,
                "error",
                {},
                BytesIO(json.dumps(payload).encode()),
            )

        return Reply(status, payload)


@contextmanager
def plug(fake: Fake) -> Iterator[Fake]:
    with mock.patch("apx_hostinger.client.client.request.urlopen", fake.urlopen):
        yield fake
