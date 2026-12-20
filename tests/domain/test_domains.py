import unittest
from unittest import mock

from action_platform.domain_provider import DomainProviderError, Offer, PurchaseResult

from apx_hostinger.domain.catalog import Listing
from tests.support import (
    AVAILABILITY,
    CATALOG,
    PORTFOLIO,
    WHOIS,
    ProviderCase,
    catalog_item,
    whois_profile,
)


def availability(*items):
    return [
        {
            "domain": d,
            "is_available": a,
            "is_alternative": False,
            "is_premium": p,
            "restriction": r,
        }
        for d, a, p, r in items
    ]


class AvailabilityTest(ProviderCase):
    def test_each_tld_gets_an_offer_with_the_catalog_price(self):
        self.fake.on(
            "POST",
            AVAILABILITY,
            payload=availability(
                ("mysite.com", True, False, None), ("mysite.dev", False, False, None)
            ),
        )
        self.fake.handle(
            "GET",
            CATALOG,
            lambda body, query: (
                200,
                [catalog_item(query["name"].strip(".*"), first=799)],
            ),
        )

        offers = self.provider.availability("MySite", [".com", "dev"])

        self.assertEqual(
            offers,
            [
                Offer("mysite.com", True, 7.99, "USD", 1),
                Offer("mysite.dev", False),
            ],
        )
        (call,) = self.fake.called("POST", AVAILABILITY)
        self.assertEqual(
            call["body"],
            {"domain": "mysite", "tlds": ["com", "dev"], "with_alternatives": False},
        )

    def test_the_catalog_is_asked_for_domains_of_the_tld(self):
        self.fake.on(
            "POST", AVAILABILITY, payload=availability(("a.com", True, False, None))
        )
        self.fake.on("GET", CATALOG, payload=[catalog_item("com")])

        self.provider.availability("a", ["com"])

        (call,) = self.fake.called("GET", CATALOG)
        self.assertEqual(call["query"], {"category": "DOMAIN", "name": ".com*"})

    def test_an_unavailable_tld_costs_no_catalog_call(self):
        self.fake.on(
            "POST", AVAILABILITY, payload=availability(("a.com", False, False, None))
        )

        self.provider.availability("a", ["com"])

        self.assertEqual(self.fake.called("GET", CATALOG), [])

    def test_a_premium_domain_is_not_offered(self):
        self.fake.on(
            "POST", AVAILABILITY, payload=availability(("a.ai", True, True, None))
        )

        self.assertEqual(
            self.provider.availability("a", ["ai"]), [Offer("a.ai", False)]
        )

    def test_a_restricted_domain_is_not_offered(self):
        self.fake.on(
            "POST",
            AVAILABILITY,
            payload=availability(("a.br", True, False, "needs CNPJ")),
        )

        self.assertEqual(
            self.provider.availability("a", ["br"]), [Offer("a.br", False)]
        )

    def test_an_available_tld_missing_from_the_catalog_is_not_offered(self):
        self.fake.on(
            "POST", AVAILABILITY, payload=availability(("a.zzz", True, False, None))
        )
        self.fake.on("GET", CATALOG, payload=[])

        self.assertEqual(
            self.provider.availability("a", ["zzz"]), [Offer("a.zzz", False)]
        )

    def test_a_tld_the_answer_omits_is_not_offered(self):
        self.fake.on("POST", AVAILABILITY, payload=[])

        self.assertEqual(
            self.provider.availability("a", ["com"]), [Offer("a.com", False)]
        )

    def test_no_tlds_make_no_request(self):
        self.assertEqual(self.provider.availability("a", []), [])
        self.assertEqual(self.provider.availability("a", [" . "]), [])
        self.assertEqual(self.fake.calls, [])

    def test_an_api_failure_is_a_provider_error(self):
        self.fake.on("POST", AVAILABILITY, status=429, payload={"message": "slow"})

        with self.assertRaisesRegex(DomainProviderError, "429"):
            self.provider.availability("a", ["com"])


class QuoteTest(ProviderCase):
    def test_the_quote_is_the_offer_of_its_tld(self):
        self.fake.on(
            "POST",
            AVAILABILITY,
            payload=availability(("mysite.co.uk", True, False, None)),
        )
        self.fake.on("GET", CATALOG, payload=[catalog_item("co.uk", first=999)])

        self.assertEqual(
            self.provider.quote("MySite.co.uk"),
            Offer("mysite.co.uk", True, 9.99, "USD", 1),
        )

    def test_a_taken_domain_quotes_unavailable(self):
        self.fake.on(
            "POST", AVAILABILITY, payload=availability(("a.com", False, False, None))
        )

        offer = self.provider.quote("a.com")

        self.assertFalse(offer.available)
        self.assertIsNone(offer.price)

    def test_a_bare_name_is_refused(self):
        with self.assertRaisesRegex(DomainProviderError, "not a domain"):
            self.provider.quote("example")


class PurchaseTest(ProviderCase):
    def setUp(self):
        super().setUp()
        self.fake.on(
            "POST", AVAILABILITY, payload=availability(("new.com", True, False, None))
        )
        self.fake.on(
            "GET",
            CATALOG,
            payload=[catalog_item("com", price_id="price-com-1y", first=599)],
        )
        self.fake.on(
            "GET",
            WHOIS,
            payload=[
                whois_profile(3, "dev"),
                whois_profile(5, "com", default=False),
                whois_profile(7, "com", default=True),
            ],
        )

    def test_without_confirm_it_is_a_dry_run_and_buys_nothing(self):
        result = self.provider.purchase("new.com")

        self.assertIsInstance(result, PurchaseResult)
        self.assertTrue(result.dry_run)
        self.assertFalse(result.purchased)
        self.assertEqual(result.order, "")
        self.assertEqual(result.offer, Offer("new.com", True, 5.99, "USD", 1))
        self.assertIn("price-com-1y", result.detail)
        self.assertIn("profile 7", result.detail)
        self.assertEqual(self.fake.called("POST", PORTFOLIO), [])

    def test_confirm_sends_the_order_with_the_item_and_the_whois_profile(self):
        self.fake.on(
            "POST",
            PORTFOLIO,
            payload={"id": 991, "status": "completed", "currency": "USD"},
        )

        result = self.provider.purchase("New.com", confirm=True)

        self.assertFalse(result.dry_run)
        self.assertTrue(result.purchased)
        self.assertEqual(result.order, "991")
        self.assertEqual(result.domain, "new.com")
        (call,) = self.fake.called("POST", PORTFOLIO)
        self.assertEqual(
            call["body"],
            {
                "domain": "new.com",
                "item_id": "price-com-1y",
                "domain_contacts": {
                    "owner_id": 7,
                    "admin_id": 7,
                    "billing_id": 7,
                    "tech_id": 7,
                },
            },
        )

    def test_a_payment_still_processing_is_not_a_purchase(self):
        self.fake.on(
            "POST",
            PORTFOLIO,
            status=202,
            payload={"id": 12, "status": "payment_initiated", "message": "wait"},
        )

        result = self.provider.purchase("new.com", confirm=True)

        self.assertFalse(result.dry_run)
        self.assertFalse(result.purchased)
        self.assertEqual(result.order, "12")
        self.assertEqual(result.detail, "wait")

    def test_a_payment_without_a_message_has_a_default_detail(self):
        self.fake.on(
            "POST",
            PORTFOLIO,
            status=202,
            payload={"id": 12, "status": "payment_initiated"},
        )

        result = self.provider.purchase("new.com", confirm=True)

        self.assertIn("still being processed", result.detail)

    def test_an_order_that_did_not_complete_is_not_a_purchase(self):
        self.fake.on("POST", PORTFOLIO, payload={"id": 13, "status": "failed"})

        result = self.provider.purchase("new.com", confirm=True)

        self.assertFalse(result.purchased)
        self.assertEqual(result.order, "13")
        self.assertIn("failed", result.detail)

    def test_an_order_without_a_status_is_not_a_purchase(self):
        self.fake.on("POST", PORTFOLIO, payload=None)

        result = self.provider.purchase("new.com", confirm=True)

        self.assertFalse(result.purchased)
        self.assertIn("unknown", result.detail)

    def test_a_refused_order_is_a_provider_error(self):
        self.fake.on("POST", PORTFOLIO, status=422, payload={"message": "no funds"})

        with self.assertRaisesRegex(DomainProviderError, "422"):
            self.provider.purchase("new.com", confirm=True)

    def test_a_taken_domain_is_refused_dry_or_not(self):
        self.fake.on(
            "POST", AVAILABILITY, payload=availability(("new.com", False, False, None))
        )

        for confirm in (False, True):
            with self.assertRaisesRegex(DomainProviderError, "not available"):
                self.provider.purchase("new.com", confirm=confirm)

        self.assertEqual(self.fake.called("POST", PORTFOLIO), [])

    def test_a_tld_without_a_catalog_price_is_refused(self):
        self.fake.on("GET", CATALOG, payload=[])

        with self.assertRaisesRegex(DomainProviderError, "not available"):
            self.provider.purchase("new.com", confirm=True)

    def test_a_price_that_vanishes_after_the_quote_is_refused(self):
        gone = [Listing("com", "x", 1.0, "USD", 1), None]

        with (
            mock.patch.object(self.provider, "price", side_effect=gone),
            self.assertRaisesRegex(DomainProviderError, "no catalog price"),
        ):
            self.provider.purchase("new.com", confirm=True)

    def test_no_whois_profile_for_the_tld_is_refused_before_any_order(self):
        self.fake.on("GET", WHOIS, payload=[whois_profile(3, "dev")])

        for confirm in (False, True):
            with self.assertRaisesRegex(DomainProviderError, "WHOIS profile for .com"):
                self.provider.purchase("new.com", confirm=confirm)

        self.assertEqual(self.fake.called("POST", PORTFOLIO), [])

    def test_a_non_default_profile_is_used_when_it_is_the_only_one(self):
        self.fake.on("GET", WHOIS, payload=[whois_profile(5, "com", default=False)])
        self.fake.on("POST", PORTFOLIO, payload={"id": 1, "status": "completed"})

        self.provider.purchase("new.com", confirm=True)

        body = self.fake.called("POST", PORTFOLIO)[0]["body"]
        self.assertEqual(body["domain_contacts"]["owner_id"], 5)

    def test_a_bare_name_is_refused(self):
        with self.assertRaisesRegex(DomainProviderError, "not a domain"):
            self.provider.purchase("new")


if __name__ == "__main__":
    unittest.main()
