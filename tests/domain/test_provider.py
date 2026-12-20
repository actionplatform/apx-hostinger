import os
import unittest
from importlib.metadata import entry_points
from unittest import mock

from action_platform.abc.plugin import Option
from action_platform.domain_provider import DomainProvider, DomainProviderError, Step

import apx_hostinger
from apx_hostinger import HostingerProvider
from apx_hostinger.domain.dns import record_type, relative
from apx_hostinger.domain.registrar import buyable, split
from tests.support import PORTFOLIO, TOKEN, ProviderCase


class MetadataTest(unittest.TestCase):
    def test_it_is_a_domain_provider(self):
        self.assertTrue(issubclass(HostingerProvider, DomainProvider))
        self.assertEqual(HostingerProvider.slug, "hostinger")
        self.assertEqual(HostingerProvider.name, "Hostinger")
        self.assertTrue(HostingerProvider.writes_dns)

    def test_the_connect_form_asks_for_the_token(self):
        (option,) = HostingerProvider.options

        self.assertIsInstance(option, Option)
        self.assertEqual(option.key, "api_token")
        self.assertEqual(option.label, "API token")
        self.assertEqual(option.kind, "secret")

    def test_the_package_exports_the_provider(self):
        self.assertIs(apx_hostinger.HostingerProvider, HostingerProvider)

    def test_the_entry_point_is_registered(self):
        found = {
            ep.name: ep.value
            for ep in entry_points(group="action_platform.domain_provider")
        }

        self.assertEqual(found.get("hostinger"), "apx_hostinger:HostingerProvider")

    def test_the_constructor_keeps_the_settings(self):
        provider = HostingerProvider({"api_token": "x", "other": "y"})

        self.assertEqual(provider.settings, {"api_token": "x", "other": "y"})


class TokenTest(unittest.TestCase):
    def test_the_token_comes_from_the_environment_when_not_given(self):
        with mock.patch.dict(os.environ, {"AP_HOSTINGER_API_TOKEN": "env"}, clear=True):
            self.assertEqual(HostingerProvider({}).api_token, "env")

    def test_no_token_refuses_every_call_naming_the_setting(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            provider = HostingerProvider({})

        for call in (
            provider.zones,
            lambda: provider.records("a.com"),
            lambda: provider.set_record("a.com", "@", "A", "1.1.1.1"),
            lambda: provider.delete_record("a.com", "@", "A"),
            lambda: provider.availability("a", ["com"]),
            lambda: provider.quote("a.com"),
            lambda: provider.purchase("a.com"),
        ):
            with self.assertRaisesRegex(DomainProviderError, "api_token"):
                call()


class CheckTest(ProviderCase):
    def test_a_working_token_passes_both_steps(self):
        self.fake.on(
            "GET", PORTFOLIO, payload=[{"domain": "a.com", "status": "active"}]
        )

        steps = self.provider.check()

        self.assertEqual([s.name for s in steps], ["token", "api"])
        self.assertTrue(all(isinstance(s, Step) and s.ok for s in steps))
        self.assertIn("1 domains", steps[1].detail)

    def test_no_token_fails_without_a_request(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            steps = HostingerProvider({}).check()

        self.assertEqual(steps, [Step("token", False, "no API token")])
        self.assertEqual(self.fake.calls, [])

    def test_a_rejected_token_fails_the_api_step_without_the_secret(self):
        self.fake.on(
            "GET", PORTFOLIO, status=401, payload={"message": "Unauthenticated"}
        )

        steps = self.provider.check()

        self.assertTrue(steps[0].ok)
        self.assertFalse(steps[1].ok)
        self.assertIn("401", steps[1].detail)
        self.assertNotIn(TOKEN, steps[1].detail)

    def test_an_empty_portfolio_still_passes(self):
        self.fake.on("GET", PORTFOLIO, payload=None)

        self.assertTrue(self.provider.check()[1].ok)


class HelperTest(unittest.TestCase):
    def test_relative_names(self):
        self.assertEqual(relative("example.com", "@"), "@")
        self.assertEqual(relative("example.com", ""), "@")
        self.assertEqual(relative("example.com", "example.com"), "@")
        self.assertEqual(relative("example.com", "EXAMPLE.com."), "@")
        self.assertEqual(relative("example.com", "www"), "www")
        self.assertEqual(relative("example.com", "www.example.com"), "www")
        self.assertEqual(relative("example.com", "a.b.example.com"), "a.b")
        self.assertEqual(relative("example.com", "www.other.org"), "www.other.org")
        self.assertEqual(relative("Example.com.", "api"), "api")

    def test_record_types(self):
        self.assertEqual(record_type("txt"), "TXT")
        self.assertEqual(record_type(" mx "), "MX")

        with self.assertRaisesRegex(DomainProviderError, "unsupported"):
            record_type("WAT")

    def test_split(self):
        self.assertEqual(split("Example.COM"), ("example", "com"))
        self.assertEqual(split("example.co.uk."), ("example", "co.uk"))

        for bad in ("example", ".com", ""):
            with self.assertRaisesRegex(DomainProviderError, "not a domain"):
                split(bad)

    def test_buyable(self):
        self.assertTrue(buyable({"is_available": True}))
        self.assertFalse(buyable(None))
        self.assertFalse(buyable({"is_available": False}))
        self.assertFalse(buyable({"is_available": True, "is_premium": True}))
        self.assertFalse(buyable({"is_available": True, "restriction": "x"}))


if __name__ == "__main__":
    unittest.main()
