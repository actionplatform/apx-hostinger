"""Shared setup for provider tests: a provider holding a token, a fake API behind it."""

import os
import unittest
from unittest import mock

from apx_hostinger import HostingerProvider
from tests.fake import Fake, plug

TOKEN = "tok-123"
PORTFOLIO = "/api/domains/v1/portfolio"
CATALOG = "/api/billing/v1/catalog"
WHOIS = "/api/domains/v1/whois"
AVAILABILITY = "/api/domains/v1/availability"


def zone_path(domain="example.com"):
    return f"/api/dns/v1/zones/{domain}"


def catalog_item(tld="com", price_id=None, amount=1599, first=599):
    return {
        "id": f"domain-{tld}",
        "name": f".{tld.upper()} domain",
        "category": "DOMAIN",
        "prices": [
            {
                "id": price_id or f"price-{tld}-1y",
                "currency": "USD",
                "price": amount,
                "first_period_price": first,
                "period": 1,
                "period_unit": "year",
            }
        ],
    }


def whois_profile(id=7, tld="com", default=True):
    return {"id": id, "tld": tld, "is_default": default, "country": "BR"}


class ProviderCase(unittest.TestCase):
    def setUp(self):
        self.fake = Fake()
        env = mock.patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        net = plug(self.fake)
        net.__enter__()
        self.addCleanup(net.__exit__, None, None, None)
        self.provider = HostingerProvider({"api_token": TOKEN})
