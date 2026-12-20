"""The Hostinger public API (`https://developers.hostinger.com`, bearer token) over plain urllib."""

from __future__ import annotations

import json
from typing import Any, NamedTuple
from urllib import error, parse, request

from action_platform.domain_provider import DomainProviderError

BASE_URL = "https://developers.hostinger.com"
TIMEOUT = 30


class Response(NamedTuple):
    status: int
    data: Any


class ApiError(DomainProviderError):
    def __init__(self, status: int, detail: str) -> None:
        hint = " (the API token is wrong or revoked)" if status == 401 else ""
        super().__init__(f"hostinger answered {status}: {detail}{hint}")
        self.status = status
        self.detail = detail


class Hostinger:
    """One Hostinger account: JSON calls against its API with the token."""

    def __init__(self, token: str, base_url: str = BASE_URL) -> None:
        self.token = token
        self.base_url = base_url.rstrip("/")

    def get(self, path: str, **query: Any) -> Any:
        return self.send("GET", path, query=query).data

    def post(self, path: str, body: dict[str, Any] | None = None) -> Any:
        return self.send("POST", path, body or {}).data

    def put(self, path: str, body: dict[str, Any]) -> Any:
        return self.send("PUT", path, body).data

    def delete(self, path: str, body: dict[str, Any] | None = None) -> Any:
        return self.send("DELETE", path, body).data

    def send(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
    ) -> Response:
        target = f"{self.base_url}{path}"

        if query:
            target += "?" + parse.urlencode(query)

        data = json.dumps(body).encode() if body is not None else None
        req = request.Request(target, data=data, method=method)
        req.add_header("authorization", f"Bearer {self.token}")
        req.add_header("accept", "application/json")

        if data is not None:
            req.add_header("content-type", "application/json")

        try:
            with request.urlopen(req, timeout=TIMEOUT) as response:
                status = response.status
                text = response.read().decode(errors="replace")
        except error.HTTPError as e:
            raise ApiError(e.code, e.read().decode(errors="replace")[:300]) from e
        except (error.URLError, TimeoutError) as e:
            raise DomainProviderError(
                f"hostinger unreachable at {self.base_url}: {e}"
            ) from e

        try:
            payload = json.loads(text) if text.strip() else None
        except ValueError as e:
            raise DomainProviderError("hostinger answered something not JSON") from e

        return Response(status, payload)


def segment(value: str) -> str:
    """A domain as one path segment."""
    return parse.quote(value, safe="")
