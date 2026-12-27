import unittest

from action_platform.domain_provider import DnsRecord, DomainProviderError

from tests.support import PORTFOLIO, ProviderCase, zone_path

ZONE = [
    {
        "name": "@",
        "type": "A",
        "ttl": 14400,
        "records": [{"content": "1.1.1.1", "is_disabled": False}],
    },
    {
        "name": "@",
        "type": "TXT",
        "ttl": 300,
        "records": [
            {"content": "v=spf1 -all", "is_disabled": False},
            {"content": "off", "is_disabled": True},
        ],
    },
    {
        "name": "www",
        "type": "CNAME",
        "records": [{"content": "example.com."}],
    },
]


class ZonesTest(ProviderCase):
    def test_active_and_pending_setup_domains_are_zones(self):
        self.fake.on(
            "GET",
            PORTFOLIO,
            payload=[
                {"domain": "a.com", "status": "active"},
                {"domain": "b.com", "status": "expired"},
                {"domain": None, "status": "active"},
                {"domain": "c.com", "status": "pending_setup"},
                {"domain": "d.dev", "status": "active"},
                {"domain": "e.com", "status": "pending_verification"},
            ],
        )

        self.assertEqual(self.provider.zones(), ["a.com", "c.com", "d.dev"])

    def test_no_domains_is_an_empty_list(self):
        self.fake.on("GET", PORTFOLIO, payload=[])

        self.assertEqual(self.provider.zones(), [])

    def test_the_call_carries_the_token(self):
        self.fake.on("GET", PORTFOLIO, payload=[])
        self.provider.zones()

        self.assertEqual(
            self.fake.calls[0]["headers"]["authorization"], "Bearer tok-123"
        )

    def test_an_api_failure_is_a_provider_error(self):
        self.fake.on("GET", PORTFOLIO, status=500, payload={"message": "boom"})

        with self.assertRaisesRegex(DomainProviderError, "500"):
            self.provider.zones()


class RecordsTest(ProviderCase):
    def test_every_value_is_a_record_with_its_ttl(self):
        self.fake.on("GET", zone_path(), payload=ZONE)

        self.assertEqual(
            self.provider.records("example.com"),
            [
                DnsRecord("example.com", "@", "A", "1.1.1.1", 14400),
                DnsRecord("example.com", "@", "TXT", "v=spf1 -all", 300),
                DnsRecord("example.com", "www", "CNAME", "example.com.", 300),
            ],
        )

    def test_disabled_values_are_left_out(self):
        self.fake.on("GET", zone_path(), payload=ZONE)

        contents = [r.content for r in self.provider.records("example.com")]

        self.assertNotIn("off", contents)

    def test_an_empty_zone(self):
        self.fake.on("GET", zone_path(), payload=[])

        self.assertEqual(self.provider.records("example.com"), [])

    def test_a_missing_zone_is_an_error(self):
        self.fake.on("GET", zone_path(), status=404, payload={"message": "none"})

        with self.assertRaisesRegex(DomainProviderError, "404"):
            self.provider.records("example.com")


class SetRecordTest(ProviderCase):
    def setUp(self):
        super().setUp()
        self.fake.on("POST", zone_path() + "/validate", payload={"message": "ok"})
        self.fake.on("PUT", zone_path(), payload={"message": "ok"})

    def test_it_validates_then_replaces_the_set(self):
        record = self.provider.set_record("example.com", "www", "a", "2.2.2.2", 600)

        self.assertEqual(record, DnsRecord("example.com", "www", "A", "2.2.2.2", 600))
        self.assertEqual([c["method"] for c in self.fake.calls], ["POST", "PUT"])
        expected = {
            "overwrite": True,
            "zone": [
                {
                    "name": "www",
                    "type": "A",
                    "ttl": 600,
                    "records": [{"content": "2.2.2.2"}],
                }
            ],
        }
        self.assertEqual(self.fake.calls[0]["body"], expected)
        self.assertEqual(self.fake.calls[1]["body"], expected)

    def test_the_default_ttl_is_300(self):
        record = self.provider.set_record("example.com", "@", "TXT", "hello")

        self.assertEqual(record.ttl, 300)
        self.assertEqual(self.fake.calls[1]["body"]["zone"][0]["ttl"], 300)

    def test_a_full_name_becomes_relative(self):
        record = self.provider.set_record(
            "example.com", "api.example.com", "A", "1.1.1.1"
        )

        self.assertEqual(record.name, "api")
        self.assertEqual(self.fake.calls[1]["body"]["zone"][0]["name"], "api")

    def test_the_apex_is_an_at(self):
        record = self.provider.set_record("example.com", "example.com", "A", "1.1.1.1")

        self.assertEqual(record.name, "@")

    def test_a_validation_failure_writes_nothing(self):
        self.fake.on(
            "POST", zone_path() + "/validate", status=422, payload={"message": "bad"}
        )

        with self.assertRaisesRegex(DomainProviderError, "422"):
            self.provider.set_record("example.com", "@", "A", "nope")

        self.assertEqual(self.fake.called("PUT", zone_path()), [])

    def test_a_write_failure_is_a_provider_error(self):
        self.fake.on("PUT", zone_path(), status=500, payload={"message": "boom"})

        with self.assertRaisesRegex(DomainProviderError, "500"):
            self.provider.set_record("example.com", "@", "A", "1.1.1.1")

    def test_an_unknown_type_is_refused_before_any_request(self):
        with self.assertRaisesRegex(DomainProviderError, "unsupported"):
            self.provider.set_record("example.com", "@", "WAT", "x")

        self.assertEqual(self.fake.calls, [])


class DeleteRecordTest(ProviderCase):
    def test_it_deletes_the_name_and_type(self):
        self.fake.on("GET", zone_path(), payload=ZONE)
        self.fake.on("DELETE", zone_path(), payload={"message": "ok"})

        self.assertIsNone(self.provider.delete_record("example.com", "www", "cname"))

        (call,) = self.fake.called("DELETE", zone_path())
        self.assertEqual(call["body"], {"filters": [{"name": "www", "type": "CNAME"}]})

    def test_a_full_name_is_relative(self):
        self.fake.on("GET", zone_path(), payload=ZONE)
        self.fake.on("DELETE", zone_path(), payload={"message": "ok"})

        self.provider.delete_record("example.com", "www.example.com", "CNAME")

        self.assertEqual(
            self.fake.called("DELETE", zone_path())[0]["body"]["filters"][0]["name"],
            "www",
        )

    def test_a_missing_record_is_not_an_error_and_deletes_nothing(self):
        self.fake.on("GET", zone_path(), payload=ZONE)

        self.assertIsNone(self.provider.delete_record("example.com", "ghost", "A"))
        self.assertEqual(self.fake.called("DELETE", zone_path()), [])

    def test_the_same_name_with_another_type_is_not_a_match(self):
        self.fake.on("GET", zone_path(), payload=ZONE)

        self.provider.delete_record("example.com", "www", "A")

        self.assertEqual(self.fake.called("DELETE", zone_path()), [])

    def test_a_record_gone_in_between_is_not_an_error(self):
        self.fake.on("GET", zone_path(), payload=ZONE)
        self.fake.on("DELETE", zone_path(), status=404, payload={"message": "none"})

        self.assertIsNone(self.provider.delete_record("example.com", "www", "CNAME"))

    def test_another_failure_is_raised(self):
        self.fake.on("GET", zone_path(), payload=ZONE)
        self.fake.on("DELETE", zone_path(), status=409, payload={"message": "disabled"})

        with self.assertRaisesRegex(DomainProviderError, "409"):
            self.provider.delete_record("example.com", "www", "CNAME")

    def test_a_missing_zone_is_an_error(self):
        self.fake.on("GET", zone_path(), status=404, payload={"message": "none"})

        with self.assertRaisesRegex(DomainProviderError, "404"):
            self.provider.delete_record("example.com", "www", "CNAME")

    def test_an_unknown_type_is_refused(self):
        with self.assertRaisesRegex(DomainProviderError, "unsupported"):
            self.provider.delete_record("example.com", "www", "WAT")


if __name__ == "__main__":
    unittest.main()
