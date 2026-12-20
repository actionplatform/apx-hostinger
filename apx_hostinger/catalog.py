"""The billing catalog as prices: which catalog price buys a domain of a TLD for one year, and what it costs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from action_platform.domain_provider import Offer

CENTS = 100


@dataclass(frozen=True)
class Listing:
    """The catalog price of a TLD: `item_id` is what an order names."""

    tld: str
    item_id: str
    price: float
    currency: str
    period_years: int

    def offer(self, domain: str) -> Offer:
        return Offer(domain, True, self.price, self.currency, self.period_years)


def clean_tld(tld: str) -> str:
    return tld.strip().lstrip(".").lower()


def matches(name: str, tld: str) -> bool:
    label = name.strip().lower()
    prefix = f".{tld}"

    if not label.startswith(prefix):
        return False

    rest = label[len(prefix) :]

    return not rest or not (rest[0].isalnum() or rest[0] == ".")


def years(price: dict[str, Any]) -> int:
    unit = price.get("period_unit")
    period = int(price.get("period") or 1)

    if unit == "year":
        return period

    if unit == "month":
        return max(period // 12, 1)

    return 0


def cents(price: dict[str, Any]) -> int:
    first = price.get("first_period_price")

    return int(first if first else price.get("price") or 0)


def listing(tld: str, items: list[dict[str, Any]]) -> Listing | None:
    """The one-year price of `tld` among catalog `items`, the shortest period when no price is yearly."""
    tld = clean_tld(tld)

    for item in items:
        if not matches(str(item.get("name", "")), tld):
            continue

        prices = [p for p in item.get("prices") or [] if p.get("id")]
        yearly = [p for p in prices if years(p) == 1]
        chosen = yearly[0] if yearly else (prices[0] if prices else None)

        if chosen is None:
            continue

        return Listing(
            tld,
            str(chosen["id"]),
            cents(chosen) / CENTS,
            str(chosen.get("currency", "")).upper(),
            years(chosen) or 1,
        )

    return None
