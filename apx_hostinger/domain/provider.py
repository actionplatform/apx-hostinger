"""The `hostinger` domain provider: DNS zones and records, availability, quotes and purchases through the Hostinger public API."""

from __future__ import annotations

from collections.abc import Mapping
from typing import ClassVar

from action_platform.abc.plugin import Option
from action_platform.domain_provider import DomainProvider, DomainProviderError, Step

from apx_hostinger.client.client import Hostinger
from apx_hostinger.client.settings import setting
from apx_hostinger.domain.dns import Dns
from apx_hostinger.domain.registrar import Registrar


class HostingerProvider(Dns, Registrar, DomainProvider):
    slug = "hostinger"
    name = "Hostinger"
    options: ClassVar[tuple[Option, ...]] = (
        Option(
            key="api_token",
            label="API token",
            kind="secret",
            help="hPanel > Profile > API",
            required=True,
        ),
    )
    writes_dns: ClassVar[bool] = True

    def __init__(self, settings: Mapping[str, str]) -> None:
        super().__init__(settings)
        self.api_token = self.resolve_token()

    def resolve_token(self) -> str | None:
        return setting("api_token", explicit=self.settings)

    def client(self) -> Hostinger:
        if not self.api_token:
            raise DomainProviderError(
                "hostinger: set the api_token option, or AP_HOSTINGER_API_TOKEN "
                "on a machine (hPanel > Profile > API)"
            )

        return Hostinger(self.api_token)

    def check(self) -> list[Step]:
        if not self.api_token:
            return [Step("token", False, "no API token")]

        steps = [Step("token", True, "an API token is set")]

        try:
            found = self.client().get("/api/domains/v1/portfolio")
        except DomainProviderError as e:
            return [*steps, Step("api", False, str(e))]

        return [*steps, Step("api", True, f"{len(found or [])} domains in the account")]
