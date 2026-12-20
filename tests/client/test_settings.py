import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from action_platform.core.security import destination
from action_platform.core.security.destination import NetworkPolicy
from action_platform.plugins import FileOptions

from apx_hostinger.client.settings import setting


def on_platform():
    return mock.patch.object(destination, "POLICY", [NetworkPolicy(enforce=True)])


class SettingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.options = FileOptions("hostinger", Path(self.tmp.name))

    def test_the_explicit_settings_come_first(self):
        env = {"AP_HOSTINGER_API_TOKEN": "env", "HOSTINGER_API_TOKEN": "plain"}

        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(setting("api_token", {"api_token": "given"}), "given")

    def test_the_prefixed_name_comes_before_the_plain_one(self):
        env = {"AP_HOSTINGER_API_TOKEN": "prefixed", "HOSTINGER_API_TOKEN": "plain"}

        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(setting("api_token"), "prefixed")

    def test_a_machine_falls_back_on_the_plain_name(self):
        with mock.patch.dict(os.environ, {"HOSTINGER_API_TOKEN": "plain"}, clear=True):
            self.assertEqual(setting("api_token"), "plain")

    def test_the_environment_comes_before_the_stored_options(self):
        self.options.set("api_token", "stored")

        with mock.patch.dict(os.environ, {"HOSTINGER_API_TOKEN": "plain"}, clear=True):
            self.assertEqual(setting("api_token", options=self.options), "plain")

    def test_the_stored_options_are_the_last_resort(self):
        self.options.set("api_token", "stored")

        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(setting("api_token", options=self.options), "stored")

    def test_an_empty_explicit_value_falls_through(self):
        with mock.patch.dict(os.environ, {"HOSTINGER_API_TOKEN": "plain"}, clear=True):
            self.assertEqual(setting("api_token", {"api_token": ""}), "plain")

    def test_nothing_set_is_none(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(setting("api_token", options=self.options))

    def test_the_platform_never_reads_the_worker_environment(self):
        env = {"AP_HOSTINGER_API_TOKEN": "env", "HOSTINGER_API_TOKEN": "plain"}

        with on_platform(), mock.patch.dict(os.environ, env, clear=True):
            self.assertIsNone(setting("api_token"))
            self.assertEqual(setting("api_token", {"api_token": "org"}), "org")

    def test_the_platform_reads_the_options_handed_over(self):
        self.options.set("api_token", "org")

        with on_platform(), mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(setting("api_token", options=self.options), "org")

    def test_the_platform_never_reads_an_options_file(self):
        with (
            on_platform(),
            mock.patch("action_platform.plugins.environment.FileOptions") as file,
        ):
            self.assertIsNone(setting("api_token"))

        file.assert_not_called()


if __name__ == "__main__":
    unittest.main()
