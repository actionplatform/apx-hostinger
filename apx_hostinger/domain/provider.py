"""The `hostinger` domain provider: DNS zones and records, availability, quotes and purchases through the Hostinger public API."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from action_platform.abc.plugin import Option
from action_platform.domain_provider import (
    DnsRecord,
    DomainProvider,
    DomainProviderError,
    Offer,
    PurchaseResult,
    Step,
)

from apx_hostinger.client.client import ApiError, Hostinger, segment
from apx_hostinger.client.settings import setting
from apx_hostinger.domain.catalog import Listing, clean_tld, listing

RECORD_TYPES = ("A", "AAAA", "CNAME", "ALIAS", "MX", "TXT", "NS", "SOA", "SRV", "CAA")
ACTIVE = ("active",)
DEFAULT_TTL = 300
COMPLETED = "completed"
PAYMENT_PENDING = "payment_initiated"


class HostingerProvider(DomainProvider):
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

    def zones(self) -> list[str]:
        found = self.client().get("/api/domains/v1/portfolio") or []

        return [
            str(item["domain"])
            for item in found
            if item.get("domain") and item.get("status") in ACTIVE
        ]

    def records(self, zone: str) -> list[DnsRecord]:
        found = self.client().get(f"/api/dns/v1/zones/{segment(zone)}") or []
        out: list[DnsRecord] = []

        for group in found:
            for value in group.get("records") or []:
                if value.get("is_disabled"):
                    continue

                out.append(
                    DnsRecord(
                        zone,
                        str(group.get("name", "@")),
                        str(group.get("type", "")),
                        str(value.get("content", "")),
                        int(group.get("ttl") or DEFAULT_TTL),
                    )
                )

        return out

    def set_record(
        self, zone: str, name: str, type: str, content: str, ttl: int = 300
    ) -> DnsRecord:
        name = relative(zone, name)
        type = record_type(type)
        body: dict[str, Any] = {
            "overwrite": True,
            "zone": [
                {
                    "name": name,
                    "type": type,
                    "ttl": ttl,
                    "records": [{"content": content}],
                }
            ],
        }
        path = f"/api/dns/v1/zones/{segment(zone)}"
        api = self.client()
        api.post(f"{path}/validate", body)
        api.put(path, body)

        return DnsRecord(zone, name, type, content, ttl)

    def delete_record(self, zone: str, name: str, type: str) -> None:
        name = relative(zone, name)
        type = record_type(type)
        present = [r for r in self.records(zone) if r.name == name and r.type == type]

        if not present:
            return

        try:
            self.client().delete(
                f"/api/dns/v1/zones/{segment(zone)}",
                {"filters": [{"name": name, "type": type}]},
            )
        except ApiError as e:
            if e.status != 404:
                raise

    def availability(self, name: str, tlds: list[str]) -> list[Offer]:
        wanted = [clean_tld(t) for t in tlds if clean_tld(t)]

        if not wanted:
            return []

        api = self.client()
        label = name.strip().lower()
        found = (
            api.post(
                "/api/domains/v1/availability",
                {"domain": label, "tlds": wanted, "with_alternatives": False},
            )
            or []
        )
        by_domain = {str(item.get("domain", "")).lower(): item for item in found}
        offers: list[Offer] = []

        for tld in wanted:
            domain = f"{label}.{tld}"
            item = by_domain.get(domain)

            if not buyable(item):
                offers.append(Offer(domain, False))
                continue

            priced = self.price(tld)
            offers.append(priced.offer(domain) if priced else Offer(domain, False))

        return offers

    def quote(self, domain: str) -> Offer:
        label, tld = split(domain)

        return self.availability(label, [tld])[0]

    def purchase(self, domain: str, confirm: bool = False) -> PurchaseResult:
        label, tld = split(domain)
        domain = f"{label}.{tld}"
        offer = self.quote(domain)

        if not offer.available:
            raise DomainProviderError(f"hostinger: {domain} is not available to buy")

        priced = self.price(tld)

        if priced is None:
            raise DomainProviderError(f"hostinger: no catalog price for .{tld}")

        profile = self.whois_profile(tld)

        if not confirm:
            return PurchaseResult(
                domain,
                True,
                offer,
                detail=f"dry run: WHOIS profile {profile} on the account, catalog item {priced.item_id}",
            )

        result = self.client().send(
            "POST",
            "/api/domains/v1/portfolio",
            {
                "domain": domain,
                "item_id": priced.item_id,
                "domain_contacts": {
                    "owner_id": profile,
                    "admin_id": profile,
                    "billing_id": profile,
                    "tech_id": profile,
                },
            },
        )
        data = result.data or {}
        status = str(data.get("status", ""))
        order = str(data.get("id", ""))

        if result.status == 200 and status == COMPLETED:
            return PurchaseResult(domain, False, offer, True, order, status)

        if status == PAYMENT_PENDING:
            detail = str(data.get("message") or "payment is still being processed")

            return PurchaseResult(domain, False, offer, False, order, detail)

        return PurchaseResult(
            domain, False, offer, False, order, f"order status: {status or 'unknown'}"
        )

    def price(self, tld: str) -> Listing | None:
        items = self.client().get(
            "/api/billing/v1/catalog", category="DOMAIN", name=f".{tld}*"
        )

        return listing(tld, items or [])

    def whois_profile(self, tld: str) -> int:
        profiles = self.client().get("/api/domains/v1/whois") or []
        tld = clean_tld(tld)
        mine = [p for p in profiles if clean_tld(str(p.get("tld", ""))) == tld]
        mine.sort(key=lambda p: not p.get("is_default"))

        if not mine:
            raise DomainProviderError(
                f"hostinger: no WHOIS profile for .{tld} on the account "
                "(create one in hPanel > Domains > WHOIS profiles)"
            )

        return int(mine[0]["id"])


def relative(zone: str, name: str) -> str:
    """`name` relative to `zone`, `@` for the apex."""
    zone = zone.strip().rstrip(".").lower()
    name = name.strip().rstrip(".")

    if not name or name.lower() in ("@", zone):
        return "@"

    suffix = f".{zone}"

    if name.lower().endswith(suffix):
        return name[: -len(suffix)]

    return name


def record_type(type: str) -> str:
    found = type.strip().upper()

    if found not in RECORD_TYPES:
        raise DomainProviderError(f"hostinger: unsupported record type {type!r}")

    return found


def split(domain: str) -> tuple[str, str]:
    label, _, tld = domain.strip().lower().rstrip(".").partition(".")

    if not label or not tld:
        raise DomainProviderError(f"hostinger: {domain!r} is not a domain name")

    return label, clean_tld(tld)


def buyable(item: Mapping[str, Any] | None) -> bool:
    return bool(
        item
        and item.get("is_available")
        and not item.get("is_premium")
        and not item.get("restriction")
    )
