"""Domain sales of the domain context: availability, quotes and purchases through the Hostinger API."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from action_platform.domain_provider import DomainProviderError, Offer, PurchaseResult

from apx_hostinger.client.client import Hostinger
from apx_hostinger.domain.catalog import Listing, clean_tld, listing

COMPLETED = "completed"
PAYMENT_PENDING = "payment_initiated"


class Registrar:
    """Availability, quotes and purchases on a provider that has a `client()`."""

    def client(self) -> Hostinger:
        raise NotImplementedError

    def availability(self, name: str, tlds: list[str]) -> list[Offer]:
        wanted = [clean_tld(t) for t in tlds if clean_tld(t)]

        if not wanted:
            return []

        label = name.strip().lower()
        found = (
            self.client().post(
                "/api/domains/v1/availability",
                {"domain": label, "tlds": wanted, "with_alternatives": False},
            )
            or []
        )
        by_domain = {str(item.get("domain", "")).lower(): item for item in found}
        offers: list[Offer] = []

        for tld in wanted:
            domain = f"{label}.{tld}"

            if not buyable(by_domain.get(domain)):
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

        return self.order(domain, offer, priced, profile)

    def order(
        self, domain: str, offer: Offer, priced: Listing, profile: int
    ) -> PurchaseResult:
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
