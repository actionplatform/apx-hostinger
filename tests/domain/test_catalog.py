import unittest

from action_platform.domain_provider import Offer

from apx_hostinger.domain.catalog import cents, clean_tld, listing, matches, years


def price(id, amount, first=0, period=1, unit="year", currency="usd"):
    return {
        "id": id,
        "currency": currency,
        "price": amount,
        "first_period_price": first,
        "period": period,
        "period_unit": unit,
    }


def item(name, *prices):
    return {"id": name, "name": name, "category": "DOMAIN", "prices": list(prices)}


class CatalogTest(unittest.TestCase):
    def test_a_tld_is_cleaned(self):
        self.assertEqual(clean_tld(" .COM "), "com")

    def test_a_name_matches_its_own_tld_only(self):
        self.assertTrue(matches(".COM domain", "com"))
        self.assertTrue(matches(".com", "com"))
        self.assertFalse(matches(".COMPANY domain", "com"))
        self.assertFalse(matches(".co.uk domain", "co"))
        self.assertTrue(matches(".CO.UK domain", "co.uk"))
        self.assertFalse(matches("com", "com"))

    def test_years_of_a_price(self):
        self.assertEqual(years(price("a", 1)), 1)
        self.assertEqual(years(price("a", 1, period=2)), 2)
        self.assertEqual(years(price("a", 1, period=12, unit="month")), 1)
        self.assertEqual(years(price("a", 1, period=1, unit="month")), 1)
        self.assertEqual(years(price("a", 1, unit="day")), 0)

    def test_cents_prefer_the_first_period_price(self):
        self.assertEqual(cents(price("a", 1999, first=799)), 799)
        self.assertEqual(cents(price("a", 1999)), 1999)
        self.assertEqual(cents({}), 0)

    def test_the_yearly_price_is_chosen(self):
        found = listing(
            ".com",
            [
                item(
                    ".COM domain",
                    price("com-2y", 3000, period=2),
                    price("com-1y", 1599, first=599),
                )
            ],
        )

        self.assertEqual(found.item_id, "com-1y")
        self.assertEqual(found.price, 5.99)
        self.assertEqual(found.currency, "USD")
        self.assertEqual(found.period_years, 1)

    def test_without_a_yearly_price_the_first_is_used(self):
        found = listing("com", [item(".COM", price("com-2y", 3000, period=2))])

        self.assertEqual(found.item_id, "com-2y")
        self.assertEqual(found.period_years, 2)

    def test_a_price_with_no_year_period_counts_as_one(self):
        found = listing("com", [item(".COM", price("c", 100, unit="none", period=0))])

        self.assertEqual(found.period_years, 1)

    def test_an_item_without_prices_is_skipped(self):
        found = listing(
            "com", [item(".COM"), item(".COM", price("ok", 100)), item(".COM x")]
        )

        self.assertEqual(found.item_id, "ok")

    def test_prices_without_an_id_are_skipped(self):
        self.assertIsNone(listing("com", [item(".COM", {"price": 100})]))

    def test_another_tld_is_not_found(self):
        self.assertIsNone(listing("dev", [item(".COM", price("c", 100))]))
        self.assertIsNone(listing("dev", []))

    def test_a_listing_makes_an_offer(self):
        found = listing("com", [item(".COM", price("c", 1000))])

        self.assertEqual(found.offer("a.com"), Offer("a.com", True, 10.0, "USD", 1))


if __name__ == "__main__":
    unittest.main()
