"""Exercise the local request boundary using standard HTTP clients."""

from http.client import HTTPConnection
import json
from subprocess import CompletedProcess
from threading import Thread
import unittest
from unittest.mock import patch

from kinweave.server import LocalHandler, LocalServer


class LocalServiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = LocalServer(("127.0.0.1", 0), LocalHandler)
        cls.thread = Thread(target=cls.server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)

    def call(self, path, *, method="GET", body=None, **headers):
        with Connection("127.0.0.1", self.server.server_port, timeout=2) as link:
            link.request(method, path, body=body, headers=headers)
            response = link.getresponse()
            return response.status, response.headers, response.read()

    def post(self, value, *, origin=None, route="/api/assessment"):
        if origin is None:
            origin = f"http://127.0.0.1:{self.server.server_port}"
        return self.call(route, method="POST", body=json.dumps(value),
                         Origin=origin, **{"X-Kinweave": "1", "Content-Type": "application/json"})

    def test_loopback_and_asset_boundary(self):
        status, headers, body = self.call("/demo.json")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["title"], "Fern & Vale family")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.call("/demo.json", Host="example.test")[0], 403)
        self.assertEqual(self.call("/README.md")[0], 404)

    def test_valid_post_and_untrusted_origin(self):
        request = {"answers": [], "population": "record_review"}
        status, headers, body = self.post(request)
        self.assertEqual(status, 200)
        self.assertIsNone(headers.get("Access-Control-Allow-Origin"))
        self.assertEqual(json.loads(body)["disposition"], "Insufficient evidence")
        self.assertEqual(self.post(request, origin="https://example.test")[0], 403)
        self.assertEqual(self.post({"answers": [{"key": "parents", "value": []}], "population": "record_review"})[0], 422)

    def test_invalid_native_request_error_hides_payload(self):
        status, _, body = self.post({"op": "other", "payload": "Synthetic secret"}, route="/api/native")
        self.assertEqual(status, 422)
        self.assertNotIn(b"Synthetic secret", body)


    def test_native_json_primitives_are_not_successful_results(self):
        for reply in (b"null", b"42", b'"not a result"', b"false"):
            with self.subTest(reply=reply), patch(
                "kinweave.native.subprocess.run", return_value=CompletedProcess([], 0, reply)
            ):
                status, _, body = self.post({"op": "inspect"}, route="/api/native")
                self.assertEqual(status, 422)
                self.assertEqual(json.loads(body), {"error": "Native engine returned an invalid response"})

    def test_native_structured_results_are_forwarded(self):
        for reply in (b'{"generations":[]}', b"[]"):
            with self.subTest(reply=reply), patch(
                "kinweave.native.subprocess.run", return_value=CompletedProcess([], 0, reply)
            ):
                status, _, body = self.post({"op": "inspect"}, route="/api/native")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body), json.loads(reply))


class Connection(HTTPConnection):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


if __name__ == "__main__":
    unittest.main()
