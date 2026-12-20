"""The Hostinger public API (`https://developers.hostinger.com`, bearer token) over httpx."""

from __future__ import annotations

import json
from importlib import metadata
from typing import Any, NamedTuple
from urllib import parse

import httpx
from action_platform.domain_provider import DomainProviderError

BASE_URL = "https://developers.hostinger.com"
TIMEOUT = 30
PROJECT_URL = "https://github.com/actionplatform/apx-hostinger"
DETAIL_LIMIT = 200


def user_agent() -> str:
    """The identity every request announces, since the API's edge refuses a library's default."""
    try:
        version = metadata.version("apx-hostinger")
    except metadata.PackageNotFoundError:
        version = "0"

    return f"apx-hostinger/{version} (+{PROJECT_URL})"


def readable(body: str) -> str:
    """The message of an error body: a JSON title/detail/message, else the text, trimmed."""
    try:
        payload = json.loads(body)
    except ValueError:
        payload = None

    parts: list[str] = []

    if isinstance(payload, dict):
        for key in ("title", "detail", "message"):
            value = payload.get(key)

            if isinstance(value, str) and value.strip() and value not in parts:
                parts.append(value.strip())

    text = ": ".join(parts) if parts else " ".join(body.split())

    if len(text) > DETAIL_LIMIT:
        text = text[: DETAIL_LIMIT - 3].rstrip() + "..."

    return text


class Response(NamedTuple):
    status: int
    data: Any


HINTS = {
    401: " (the API token is wrong or revoked)",
    403: " (access blocked in front of the API: check the token and that requests are allowed)",
}


class ApiError(DomainProviderError):
    def __init__(self, status: int, detail: str) -> None:
        hint = HINTS.get(status, "")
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
        headers = {
            "user-agent": user_agent(),
            "authorization": f"Bearer {self.token}",
            "accept": "application/json",
        }

        try:
            with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
                response = client.request(
                    method,
                    f"{self.base_url}{path}",
                    params=query or None,
                    json=body,
                    headers=headers,
                )
                response.raise_for_status()
                status = response.status_code
                text = response.text
        except httpx.HTTPStatusError as e:
            raise ApiError(e.response.status_code, readable(e.response.text)) from e
        except httpx.HTTPError as e:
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
