import unittest
from unittest import mock
from urllib import error

from action_platform.domain_provider import DomainProviderError

from apx_hostinger.client import ApiError, Hostinger, segment
from tests.fake import Fake, plug


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.fake = Fake()
        self.api = Hostinger("secret-token")

    def test_every_call_carries_the_bearer_token(self):
        self.fake.on("GET", "/api/x", payload=[])

        with plug(self.fake):
            self.api.get("/api/x")

        headers = self.fake.calls[0]["headers"]
        self.assertEqual(headers["authorization"], "Bearer secret-token")
        self.assertEqual(headers["accept"], "application/json")
        self.assertNotIn("content-type", headers)

    def test_query_is_encoded(self):
        self.fake.on("GET", "/api/x", payload=[])

        with plug(self.fake):
            self.api.get("/api/x", name=".com*", category="DOMAIN")

        self.assertEqual(
            self.fake.calls[0]["query"], {"name": ".com*", "category": "DOMAIN"}
        )

    def test_a_body_is_sent_as_json(self):
        self.fake.on("POST", "/api/x", payload={"ok": True})
        self.fake.on("PUT", "/api/x", payload={"ok": True})
        self.fake.on("DELETE", "/api/x", payload={"ok": True})

        with plug(self.fake):
            self.assertEqual(self.api.post("/api/x", {"a": 1}), {"ok": True})
            self.api.put("/api/x", {"b": 2})
            self.api.delete("/api/x", {"c": 3})
            self.api.post("/api/x")

        bodies = [c["body"] for c in self.fake.calls]
        self.assertEqual(bodies, [{"a": 1}, {"b": 2}, {"c": 3}, {}])
        self.assertEqual(
            self.fake.calls[0]["headers"]["content-type"], "application/json"
        )

    def test_delete_without_a_body_sends_none(self):
        self.fake.on("DELETE", "/api/x")

        with plug(self.fake):
            self.assertIsNone(self.api.delete("/api/x"))

        self.assertIsNone(self.fake.calls[0]["body"])

    def test_an_empty_answer_is_none(self):
        self.fake.on("GET", "/api/x")

        with plug(self.fake):
            self.assertIsNone(self.api.get("/api/x"))

    def test_the_status_is_returned(self):
        self.fake.on("POST", "/api/x", status=202, payload={"id": 1})

        with plug(self.fake):
            response = self.api.send("POST", "/api/x", {})

        self.assertEqual((response.status, response.data), (202, {"id": 1}))

    def test_an_error_status_raises_with_the_detail(self):
        self.fake.on("GET", "/api/x", status=422, payload={"message": "bad"})

        with plug(self.fake), self.assertRaises(ApiError) as caught:
            self.api.get("/api/x")

        self.assertEqual(caught.exception.status, 422)
        self.assertIn("422", str(caught.exception))
        self.assertIn("bad", str(caught.exception))
        self.assertIsInstance(caught.exception, DomainProviderError)

    def test_a_401_names_the_token_and_never_carries_it(self):
        self.fake.on("GET", "/api/x", status=401, payload={"message": "no"})

        with plug(self.fake), self.assertRaises(ApiError) as caught:
            self.api.get("/api/x")

        self.assertIn("token", str(caught.exception))
        self.assertNotIn("secret-token", str(caught.exception))

    def test_an_unreachable_host_raises_a_provider_error(self):
        with (
            mock.patch(
                "apx_hostinger.client.request.urlopen",
                side_effect=error.URLError("refused"),
            ),
            self.assertRaisesRegex(DomainProviderError, "unreachable"),
        ):
            self.api.get("/api/x")

    def test_a_timeout_raises_a_provider_error(self):
        with (
            mock.patch(
                "apx_hostinger.client.request.urlopen", side_effect=TimeoutError()
            ),
            self.assertRaisesRegex(DomainProviderError, "unreachable"),
        ):
            self.api.get("/api/x")

    def test_an_answer_that_is_not_json_raises(self):
        reply = mock.MagicMock()
        reply.__enter__.return_value.read.return_value = b"<html>"
        reply.__enter__.return_value.status = 200

        with (
            mock.patch("apx_hostinger.client.request.urlopen", return_value=reply),
            self.assertRaisesRegex(DomainProviderError, "not JSON"),
        ):
            self.api.get("/api/x")

    def test_the_base_url_loses_its_trailing_slash(self):
        self.assertEqual(Hostinger("t", "https://h.test/").base_url, "https://h.test")

    def test_a_domain_is_one_path_segment(self):
        self.assertEqual(segment("example.com"), "example.com")
        self.assertEqual(segment("a/b"), "a%2Fb")


if __name__ == "__main__":
    unittest.main()
