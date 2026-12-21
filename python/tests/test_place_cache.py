"""Downloaded place cache and cookie handling.

Measured 2026-12-17 on Windows: v2 asset delivery needs a signed-in Studio
cookie, returns a pre-signed CDN location whose body is gzip-compressed, and
decodes to a ``<roblox!`` binary place file. These tests drive the transport
with fakes (no network, no real cookie) and pin the cache/refresh boundaries.
"""

import asyncio
import base64
import gzip
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from roblox_studio_mcp.extended import places  # noqa: E402
from roblox_studio_mcp.extended.errors import (  # noqa: E402
    CAPABILITY_DENIED, INVALID_ARGUMENT, NOT_FOUND, UNKNOWN,
)

GOOD_COOKIE = "_|WARNING:-DO-NOT-SHARE-THIS." + "A" * 240
PLACE_BYTES = b"<roblox!\x89\xff\r\n\x1a\n" + b"stub-place"


class _Resp:
    def __init__(self, body, status=200, headers=None):
        self._body = body
        self.status = status
        self.headers = headers or {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class ExtractCookie(unittest.TestCase):
    def test_extracts_a_marker_cookie_from_surrounding_text(self):
        text = "junk; .ROBLOSECURITY=" + GOOD_COOKIE + "; other=1"
        self.assertEqual(places.extract_cookie_value(text), GOOD_COOKIE)

    def test_rejects_missing_short_and_malformed_values(self):
        self.assertIsNone(places.extract_cookie_value("no marker here"))
        self.assertIsNone(places.extract_cookie_value("_|WARNING:-DO-NOT-SHARE-THIS.short"))
        self.assertIsNone(
            places.extract_cookie_value(
                "_|WARNING:-DO-NOT-SHARE-THIS." + "A" * 240 + "$"
            )
        )


class HttpGet(unittest.TestCase):
    def test_gzip_body_is_decoded_and_cookie_is_sent(self):
        raw = gzip.compress(b"<roblox!payload")
        opener = mock.Mock()
        opener.open.return_value = _Resp(raw, headers={"Content-Encoding": "gzip"})
        with mock.patch.object(places.urllib.request, "build_opener", return_value=opener) as build:
            status, body = places._http_get(
                "https://assetdelivery.roblox.com/v2/assetId/95206881",
                cookie="secret",
                timeout=2,
            )
        self.assertEqual(status, 200)
        self.assertEqual(body, b"<roblox!payload")
        self.assertTrue(build.called)
        request = opener.open.call_args[0][0]
        self.assertEqual(
            dict(request.header_items()).get("Cookie"),
            ".ROBLOSECURITY=secret",
        )

    def test_http_error_returns_the_status_without_raising(self):
        error = places.urllib.error.HTTPError(
            "https://assetdelivery.roblox.com/v2/assetId/1",
            401,
            "unauthorized",
            None,
            None,
        )
        opener = mock.Mock()
        opener.open.side_effect = error
        with mock.patch.object(places.urllib.request, "build_opener", return_value=opener):
            status, body = places._http_get(
                "https://assetdelivery.roblox.com/v2/assetId/1",
                cookie=None,
                timeout=2,
            )
        self.assertEqual(status, 401)
        self.assertEqual(body, b"")


class DownloadPlace(unittest.TestCase):
    def _run(self, side_effect, *, cookie=(GOOD_COOKIE, "ROBLOX_COOKIE_FILE")):
        with mock.patch.object(places, "get_cookie", return_value=cookie):
            with mock.patch.object(places, "_http_get", side_effect=side_effect):
                return places.download_place_bytes(95206881)

    def test_v2_location_is_fetched_without_the_cookie(self):
        calls = []

        def fake(url, *, cookie, timeout):
            calls.append((url, cookie))
            if "/v2/assetId/" in url:
                return 200, json.dumps(
                    {"locations": [{"location": "https://fts.rbxcdn.com/abc"}]}
                ).encode("utf-8")
            return 200, PLACE_BYTES

        data = self._run(fake)
        self.assertEqual(data, PLACE_BYTES)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][1], GOOD_COOKIE)
        self.assertIsNone(calls[1][1], "cookie must not go to the CDN URL")

    def test_non_roblox_download_url_is_refused(self):
        def fake(url, *, cookie, timeout):
            return 200, json.dumps(
                {"locations": [{"location": "https://evil.example/place"}]}
            ).encode("utf-8")

        with self.assertRaises(places.PlaceDownloadError) as caught:
            self._run(fake)
        self.assertEqual(caught.exception.code, UNKNOWN)
        self.assertIn("non-Roblox", caught.exception.message)

    def test_auth_error_without_cookie_names_the_env_knobs(self):
        with self.assertRaises(places.PlaceDownloadError) as caught:
            self._run(lambda url, *, cookie, timeout: (401, b"{}"), cookie=None)
        self.assertEqual(caught.exception.code, CAPABILITY_DENIED)
        self.assertIn("ROBLOX_COOKIE_FILE", caught.exception.message)
        self.assertNotIn(GOOD_COOKIE, caught.exception.message)

    def test_auth_error_with_cookie_never_echoes_the_value(self):
        with self.assertRaises(places.PlaceDownloadError) as caught:
            self._run(lambda url, *, cookie, timeout: (403, b"{}"))
        self.assertEqual(caught.exception.code, CAPABILITY_DENIED)
        self.assertIn("rejected the cookie", caught.exception.message)
        self.assertNotIn(GOOD_COOKIE, caught.exception.message)

    def test_404_is_not_found(self):
        with self.assertRaises(places.PlaceDownloadError) as caught:
            self._run(lambda url, *, cookie, timeout: (404, b""))
        self.assertEqual(caught.exception.code, NOT_FOUND)

    def test_v1_fallback_carries_the_cookie(self):
        calls = []

        def fake(url, *, cookie, timeout):
            calls.append((url, cookie))
            if "/v2/assetId/" in url:
                return 500, b""
            return 200, PLACE_BYTES

        data = self._run(fake)
        self.assertEqual(data, PLACE_BYTES)
        self.assertEqual(len(calls), 2)
        self.assertIn("/v1/asset/?id=95206881", calls[1][0])
        self.assertEqual(calls[1][1], GOOD_COOKIE)

    def test_invalid_place_id_is_rejected_before_any_request(self):
        for bad in (0, -1, "95206881", True, None):
            with self.subTest(bad=bad):
                with self.assertRaises(places.PlaceDownloadError) as caught:
                    places.download_place_bytes(bad)
                self.assertEqual(caught.exception.code, INVALID_ARGUMENT)

    def test_looks_like_place_checks_the_header(self):
        self.assertTrue(places.looks_like_place(PLACE_BYTES))
        self.assertTrue(places.looks_like_place(b"<?xml version='1.0'?><roblox/>"))
        self.assertFalse(places.looks_like_place(b'{"errors":[]}'))
        self.assertFalse(places.looks_like_place(b"<html></html>"))


class Cache(unittest.TestCase):
    def _env(self, folder):
        return mock.patch.dict(
            os.environ, {"ROBLOX_STUDIO_PLACE_CACHE": folder}
        )

    def test_second_call_reuses_the_cache_and_keys_by_place_id(self):
        with tempfile.TemporaryDirectory() as folder:
            with self._env(folder):
                with mock.patch.object(
                    places, "download_place_bytes", return_value=PLACE_BYTES
                ) as download:
                    path, cached = places.ensure_place()
                    self.assertFalse(cached)
                    self.assertEqual(path, os.path.join(folder, "place-95206881.rbxl"))
                    with open(path, "rb") as handle:
                        self.assertEqual(handle.read(), PLACE_BYTES)
                    self.assertEqual(download.call_count, 1)

                    again, cached_again = places.ensure_place(95206881)
                    self.assertTrue(cached_again)
                    self.assertEqual(again, path)
                    self.assertEqual(download.call_count, 1)

                    other, cached_other = places.ensure_place(123)
                    self.assertFalse(cached_other)
                    self.assertTrue(other.endswith("place-123.rbxl"))
                    self.assertEqual(download.call_count, 2)

    def test_empty_cache_entry_is_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            with self._env(folder):
                path = os.path.join(folder, "place-95206881.rbxl")
                with open(path, "wb"):
                    pass
                with mock.patch.object(
                    places, "download_place_bytes", return_value=PLACE_BYTES
                ) as download:
                    got, cached = places.ensure_place()
                self.assertFalse(cached)
                self.assertEqual(got, path)
                self.assertEqual(download.call_count, 1)

    def test_non_place_payload_is_refused_and_not_cached(self):
        with tempfile.TemporaryDirectory() as folder:
            with self._env(folder):
                with mock.patch.object(
                    places, "download_place_bytes", return_value=b"<html>nope</html>"
                ):
                    with self.assertRaises(places.PlaceDownloadError) as caught:
                        places.ensure_place()
                self.assertEqual(caught.exception.code, UNKNOWN)
                self.assertFalse(os.path.exists(os.path.join(folder, "place-95206881.rbxl")))

    def test_list_cached_places_ignores_unrelated_files(self):
        with tempfile.TemporaryDirectory() as folder:
            with self._env(folder):
                for name in ("place-95206881.rbxl", "place-42.rbxl", "place-x.rbxl"):
                    with open(os.path.join(folder, name), "wb") as handle:
                        handle.write(PLACE_BYTES)
                os.utime(os.path.join(folder, "place-42.rbxl"), (100, 100))
                os.utime(os.path.join(folder, "place-95206881.rbxl"), (200, 200))
                rows = places.list_cached_places()
        self.assertEqual([row["place_id"] for row in rows], [95206881, 42])
        self.assertEqual(rows[0]["kind"], "cached Roblox place")
        self.assertEqual(rows[0]["bytes"], len(PLACE_BYTES))


class CookieSources(unittest.TestCase):
    def _clean(self, **extra):
        return mock.patch.dict(os.environ, extra, clear=True)

    def test_no_env_and_no_studio_store_means_none(self):
        with self._clean():
            with mock.patch.object(places.platform, "studio_cookie_store", return_value=""):
                self.assertIsNone(places.get_cookie())

    def test_roblosecurity_env_wins(self):
        with self._clean(ROBLOSECURITY=GOOD_COOKIE):
            with mock.patch.object(places.platform, "studio_cookie_store", return_value=""):
                self.assertEqual(places.get_cookie(), (GOOD_COOKIE, "ROBLOSECURITY"))

    def test_plaintext_cookie_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "cookie.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(GOOD_COOKIE + "\n")
            with self._clean(ROBLOX_COOKIE_FILE=path):
                with mock.patch.object(places.platform, "studio_cookie_store", return_value=""):
                    self.assertEqual(places.get_cookie(), (GOOD_COOKIE, "ROBLOX_COOKIE_FILE"))

    def test_dat_cookie_file_decrypts_through_dpapi(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "RobloxCookies.dat")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(
                    {"CookiesVersion": 1, "CookiesData": base64.b64encode(b"x").decode()},
                    handle,
                )
            plain = (".ROBLOSECURITY=" + GOOD_COOKIE + "; x=1").encode()
            with self._clean(ROBLOX_COOKIE_FILE=path):
                with mock.patch.object(places, "_dpapi_unprotect", return_value=plain):
                    self.assertEqual(places.get_cookie(), (GOOD_COOKIE, "ROBLOX_COOKIE_FILE"))

    def test_default_studio_store_is_last_resort(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "RobloxCookies.dat")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(
                    {"CookiesData": base64.b64encode(b"x").decode()},
                    handle,
                )
            plain = GOOD_COOKIE.encode()
            with self._clean():
                with mock.patch.object(places.platform, "studio_cookie_store", return_value=path):
                    with mock.patch.object(places, "_dpapi_unprotect", return_value=plain):
                        self.assertEqual(places.get_cookie(), (GOOD_COOKIE, "Studio cookie store"))

    def test_missing_explicit_cookie_file_fails_loud(self):
        with self._clean(ROBLOX_COOKIE_FILE="/no/such/cookies.dat"):
            with self.assertRaises(places.PlaceDownloadError) as caught:
                places.get_cookie()
        self.assertEqual(caught.exception.code, CAPABILITY_DENIED)


class ManageInstancePlaceActions(unittest.TestCase):
    def _call(self, arguments):
        from roblox_studio_mcp import extended_server as es

        result = asyncio.run(es._call_manage_instance(None, arguments))
        return json.loads(result["content"][0]["text"])

    def test_launch_uri_explicit_universe_opens_the_uri(self):
        payload = self._opened_uri(95206881, 0)
        self.assertEqual(payload["action"], "launch_uri")
        self.assertEqual(payload["place_id"], 95206881)
        self.assertTrue(payload["dispatched"])
        self.assertFalse(payload["attached"])
        self.assertNotIn("opened", payload, "handing a URI to the OS is not an open Studio")
        self.assertEqual(
            payload["uri"],
            "roblox-studio:1+task:EditPlace+placeId:95206881+universeId:0",
        )

    def _opened_uri(self, place_id, universe_id):
        from roblox_studio_mcp.extended import instance as inst

        arguments = {"action": "launch_uri", "place_id": place_id}
        if universe_id is not None:
            arguments["universe_id"] = universe_id
        with mock.patch.object(inst.platform, "open_uri") as opened:
            result = self._call(arguments)
        opened.assert_called_once()
        self.assertEqual(opened.call_args[0][0], result["uri"])
        return result

    def test_launch_uri_omitted_universe_derives_it(self):
        from roblox_studio_mcp.extended import instance as inst

        async def fake_resolve(place_id):
            return 28220420

        with mock.patch.object(inst, "resolve_universe_id", fake_resolve):
            result = self._opened_uri(95206881, None)
        self.assertIn("universeId:28220420", result["uri"])

    def test_make_place_downloads_once_then_copies_from_cache(self):
        from roblox_studio_mcp.extended import instance as inst

        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.dict(
                os.environ, {"ROBLOX_STUDIO_PLACE_CACHE": folder}
            ):
                with mock.patch.object(
                    places, "download_place_bytes", return_value=PLACE_BYTES
                ) as download:
                    first = self._call({"action": "make_place"})
                    second = self._call({"action": "make_place"})
            try:
                self.assertEqual(first["place_id"], 95206881)
                self.assertEqual(first["source"], "downloaded")
                self.assertTrue(first["place_path"].startswith(tempfile.gettempdir()))
                self.assertEqual(
                    first["cache_path"],
                    os.path.join(folder, "place-95206881.rbxl"),
                )
                self.assertEqual(second["source"], "cache")
                self.assertNotEqual(first["place_path"], second["place_path"])
                self.assertEqual(download.call_count, 1)
                with open(first["cache_path"], "rb") as handle:
                    self.assertEqual(handle.read(), PLACE_BYTES)
            finally:
                inst.cleanup_throwaway_place(first["place_path"])
                inst.cleanup_throwaway_place(second["place_path"])

    def test_make_place_accepts_a_custom_place_id(self):
        from roblox_studio_mcp.extended import instance as inst

        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.dict(
                os.environ, {"ROBLOX_STUDIO_PLACE_CACHE": folder}
            ):
                with mock.patch.object(
                    places, "download_place_bytes", return_value=PLACE_BYTES
                ) as download:
                    result = self._call({"action": "make_place", "place_id": 123})
            try:
                self.assertEqual(result["place_id"], 123)
                download.assert_called_once_with(123)
                self.assertTrue(result["cache_path"].endswith("place-123.rbxl"))
            finally:
                inst.cleanup_throwaway_place(result["place_path"])

    def test_make_place_maps_download_failure_to_stable_code(self):
        from roblox_studio_mcp.extended.errors import ToolError

        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.dict(
                os.environ, {"ROBLOX_STUDIO_PLACE_CACHE": folder}
            ):
                with mock.patch.object(
                    places,
                    "download_place_bytes",
                    side_effect=places.PlaceDownloadError(
                        CAPABILITY_DENIED, "needs auth"
                    ),
                ):
                    with self.assertRaises(ToolError) as caught:
                        self._call({"action": "make_place"})
        self.assertEqual(caught.exception.code, CAPABILITY_DENIED)
        self.assertIn("needs auth", caught.exception.message)

    def test_places_lists_cached_places_without_network(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "place-777.rbxl"), "wb") as handle:
                handle.write(PLACE_BYTES)
            with mock.patch.dict(
                os.environ, {"ROBLOX_STUDIO_PLACE_CACHE": folder}
            ):
                with mock.patch.object(
                    places, "download_place_bytes", side_effect=AssertionError("network")
                ):
                    result = self._call({"action": "places"})
        self.assertEqual(result["action"], "places")
        self.assertEqual(result["default_place_id"], 95206881)
        self.assertEqual([row["place_id"] for row in result["cached"]], [777])


if __name__ == "__main__":
    unittest.main()