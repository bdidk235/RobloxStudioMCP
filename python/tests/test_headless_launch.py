"""Headless Studio launch support (Early Access build, ZHeadlessDaemon).

The 2026-12-17 Early Access announcement documents the exact CLI shapes:
``-localPlaceFile <path> --headless``, ``-placeId <id> --headless`` or
``--headless`` alone; mesh rows carry ``headless: true`` and a placeless
headless Studio reports ``mode: Unavailable`` / ``Place is not open``.
These tests pin argument construction, log parsing, row matching, and the
extended_manage_instance surface without launching a Studio.
"""

import asyncio
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from roblox_studio_mcp import extended_server as es  # noqa: E402
from roblox_studio_mcp.extended import instance as inst  # noqa: E402
from roblox_studio_mcp.extended import logid  # noqa: E402
from roblox_studio_mcp.extended import registry  # noqa: E402


def _headless_log(args):
    return "C:\\Users\\User\\AppData\\Local\\Roblox\\Versions\\version-x\\RobloxStudioBeta.exe " + args + "\n"


class BuildLaunchArgs(unittest.TestCase):
    def _place(self, directory, name="Baseplate-1.rbxl"):
        path = os.path.join(directory, name)
        with open(path, "wb") as handle:
            handle.write(b"stub")
        return path

    def test_desktop_keeps_the_measured_route(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._place(folder)
            self.assertEqual(
                inst.build_launch_args(path),
                ["--task", "EditFile", "--localPlaceFile", os.path.abspath(path)],
            )

    def test_headless_local_file_uses_single_dash_and_no_task(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._place(folder)
            self.assertEqual(
                inst.build_launch_args(path, headless=True),
                ["-localPlaceFile", os.path.abspath(path), "--headless"],
            )

    def test_headless_place_id(self):
        self.assertEqual(
            inst.build_launch_args(place_id=95206881, headless=True),
            ["-placeId", "95206881", "--headless"],
        )

    def test_headless_no_place_is_just_the_flag(self):
        self.assertEqual(inst.build_launch_args(headless=True), ["--headless"])

    def test_invalid_combinations_refuse_before_spawn(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._place(folder)
            for kwargs in (
                {"place_path": path, "place_id": 1, "headless": True},
                {"place_path": path, "place_id": 1, "headless": False},
                {"place_id": 1, "headless": False},
                {"place_id": 0, "headless": True},
                {"place_id": True, "headless": True},
                {"place_path": os.path.join(folder, "missing.rbxl"), "headless": True},
                {"headless": False},
            ):
                with self.subTest(kwargs=kwargs):
                    with self.assertRaises((ValueError, FileNotFoundError)):
                        inst.build_launch_args(**kwargs)


class CommandLineAndLogParsing(unittest.TestCase):
    def test_headless_local_file_place_path_and_role(self):
        cmd = '"C:\\x\\RobloxStudioBeta.exe" -localPlaceFile C:\\tmp\\My Place.rbxl --headless'
        self.assertEqual(inst.place_from_command_line(cmd), "My Place.rbxl")
        self.assertEqual(inst.role_from_command_line(cmd), inst.ROLE_EDIT)
        got = logid.parse_identity(_headless_log("-localPlaceFile C:\\tmp\\My Place.rbxl --headless"))
        expected_place_path = "C:\\tmp\\My Place.rbxl"
        self.assertTrue(got["headless"])
        self.assertEqual(got["place_path"], expected_place_path)
        self.assertIsNone(got["task"])

    def test_headless_place_id(self):
        cmd = '"C:\\x\\RobloxStudioBeta.exe" -placeId 95206881 --headless'
        self.assertEqual(inst.role_from_command_line(cmd), inst.ROLE_EDIT)
        self.assertIsNone(inst.place_from_command_line(cmd))
        got = logid.parse_identity(_headless_log("-placeId 95206881 --headless"))
        self.assertTrue(got["headless"])
        self.assertEqual(got["place_id"], 95206881)
        self.assertIsNone(got["place_path"])
        self.assertIsNone(got["task"])

    def test_headless_no_place(self):
        cmd = '"C:\\x\\RobloxStudioBeta.exe" --headless'
        self.assertEqual(inst.role_from_command_line(cmd), inst.ROLE_EDIT)
        self.assertIsNone(inst.place_from_command_line(cmd))
        got = logid.parse_identity(_headless_log("--headless"))
        self.assertTrue(got["headless"])
        self.assertIsNone(got["place_path"])
        self.assertIsNone(got["place_id"])
        self.assertIsNone(got["task"])

    def test_non_headless_is_not_marked_headless(self):
        got = logid.parse_identity(
            _headless_log("--task EditFile --localPlaceFile C:\\tmp\\A.rbxl")
        )
        self.assertFalse(got["headless"])


class RowMatching(unittest.TestCase):
    def test_placeless_headless_row_matches_placeless_headless_log(self):
        identity = {"headless": True, "place_path": None, "place_id": None}
        self.assertTrue(
            inst._row_matches_identity(
                {"id": "s", "name": None, "headless": True, "file": None}, identity
            )
        )

    def test_non_headless_or_named_row_does_not_match_placeless_headless(self):
        identity = {"headless": True, "place_path": None, "place_id": None}
        self.assertFalse(
            inst._row_matches_identity({"id": "s", "name": "A.rbxl"}, identity)
        )
        self.assertFalse(
            inst._row_matches_identity(
                {"id": "s", "name": None, "headless": True, "file": "C:\\A.rbxl"},
                identity,
            )
        )
        self.assertFalse(
            inst._row_matches_identity(
                {"id": "s", "name": None, "headless": False}, identity
            )
        )

    def test_place_id_row_matches_by_place_id_field_or_name(self):
        identity = {"place_id": 95206881, "headless": True}
        self.assertTrue(
            inst._row_matches_identity(
                {"id": "s", "name": "Some title", "placeId": 95206881, "headless": True},
                identity,
            )
        )
        self.assertTrue(
            inst._row_matches_identity(
                {"id": "s", "name": "Game (placeId: 95206881)", "headless": True},
                identity,
            )
        )


class _Studio:
    def __init__(self, rows):
        self._rows = rows

    async def list_studios(self):
        return self._rows


class IdentifyHeadless(unittest.IsolatedAsyncioTestCase):
    async def test_new_placeless_headless_row_is_identified(self):
        identity = {"headless": True, "place_path": None, "place_id": None,
                    "task": None}
        with mock.patch.object(
            inst.logid, "live_identities", return_value={4242: identity}
        ):
            got = await inst._identify_launched(
                _Studio([{"id": "sid-h", "name": None, "headless": True}]),
                4242,
                None,
                before_ids=set(),
                live_pids=[4242],
                before_pids=set(),
            )
        self.assertEqual(got["studio_id"], "sid-h")
        self.assertTrue(got["verified"])
        self.assertEqual(got["console_writes"], 0)
        self.assertIn("headless", got["how"])

    async def test_non_headless_row_is_not_credited_to_headless_process(self):
        identity = {"headless": True, "place_path": None, "place_id": None,
                    "task": None}
        with mock.patch.object(
            inst.logid, "live_identities", return_value={4242: identity}
        ):
            got = await inst._identify_launched(
                _Studio([{"id": "sid-x", "name": "Other.rbxl"}]),
                4242,
                None,
                before_ids=set(),
                live_pids=[4242],
                before_pids=set(),
            )
        self.assertIsNone(got["studio_id"])

    async def test_headless_place_id_matches_by_name(self):
        identity = {"headless": True, "place_path": None, "place_id": 95206881,
                    "task": None}
        with mock.patch.object(
            inst.logid, "live_identities", return_value={4242: identity}
        ):
            got = await inst._identify_launched(
                _Studio([{"id": "sid-p", "name": "Game (placeId: 95206881)",
                          "headless": True}]),
                4242,
                None,
                before_ids=set(),
                live_pids=[4242],
                before_pids=set(),
            )
        self.assertEqual(got["studio_id"], "sid-p")


class LaunchInstanceHeadless(unittest.IsolatedAsyncioTestCase):
    def _client(self):
        client = mock.Mock()
        client.list_studios = mock.AsyncMock(return_value=[])
        client.close = mock.AsyncMock()
        return client

    def _proc(self):
        proc = mock.Mock()
        proc.pid = 4242
        proc.poll.return_value = None
        proc.returncode = None
        return proc

    async def _run_launch(self, *args, **kwargs):
        before = [{"pid": 999, "created": "/Date(0)/"}]
        after = before + [{"pid": 4242, "created": "/Date(0)/"}]
        calls = {"n": 0}

        def processes(*_args, **_kwargs):
            calls["n"] += 1
            return before if calls["n"] == 1 else after

        identified = {"studio_id": "sid-h", "mesh_name": None,
                      "verified": True, "how": "row + log"}
        with mock.patch.object(inst.subprocess, "Popen", return_value=self._proc()) as popen, \
             mock.patch.object(inst, "find_studio_exe", return_value="X.exe"), \
             mock.patch.object(inst, "list_studio_processes", side_effect=processes), \
             mock.patch.object(inst.asyncio, "sleep", new=mock.AsyncMock()), \
             mock.patch.object(inst.time, "monotonic", side_effect=[float(i) for i in range(0, 50)]), \
             mock.patch.object(inst, "_identify_launched", new=mock.AsyncMock(return_value=identified)) as identify:
            got = await inst.launch_instance(*args, studio_client=self._client(), **kwargs)
        return got, popen, identify

    async def test_headless_no_place_command_and_response(self):
        got, popen, identify = await self._run_launch(headless=True)
        self.assertEqual(popen.call_args[0][0], ["X.exe", "--headless"])
        self.assertEqual(identify.call_args.args[2], None)
        self.assertTrue(got["launched"])
        self.assertTrue(got["headless"])
        self.assertIsNone(got["opened"])
        self.assertIn("open_place", got["note"])

    async def test_headless_place_id_command_and_response(self):
        got, popen, identify = await self._run_launch(place_id=123, headless=True)
        self.assertEqual(popen.call_args[0][0], ["X.exe", "-placeId", "123", "--headless"])
        self.assertEqual(got["place_id"], 123)
        self.assertTrue(got["headless"])
        self.assertIn("close_place", got["note"])

    async def test_headless_local_file_command_and_response(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "Board.rbxl")
            with open(path, "wb") as handle:
                handle.write(b"stub")
            got, popen, identify = await self._run_launch(path, headless=True)
        self.assertEqual(
            popen.call_args[0][0],
            ["X.exe", "-localPlaceFile", os.path.abspath(path), "--headless"],
        )
        self.assertEqual(identify.call_args.args[2], "Board.rbxl")
        self.assertEqual(got["opened"], "Board.rbxl")
        self.assertTrue(got["headless"])


class ManageInstanceHeadlessArguments(unittest.TestCase):
    def _call(self, arguments):
        return asyncio.run(es._call_manage_instance(None, arguments))

    def test_headless_is_refused_on_other_actions(self):
        for action in ("list", "places", "make_place", "launch_uri", "stop"):
            with self.subTest(action=action):
                with self.assertRaises(es.ToolError) as caught:
                    self._call({"action": action, "headless": True})
                self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")
                self.assertIn("headless applies only to action='launch'",
                              caught.exception.message)

    def test_headless_must_be_bool(self):
        with self.assertRaises(es.ToolError) as caught:
            self._call({"action": "launch", "headless": "yes"})
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")
        self.assertIn("headless must be a boolean", caught.exception.message)

    def test_place_id_without_headless_uses_launch_uri(self):
        with self.assertRaises(es.ToolError) as caught:
            self._call({"action": "launch", "place_id": 95206881})
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")
        self.assertIn("headless=true", caught.exception.message)

    def test_headless_with_both_places_refused(self):
        with self.assertRaises(es.ToolError) as caught:
            self._call({"action": "launch", "headless": True,
                        "place_path": "x.rbxl", "place_id": 95206881})
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")
        self.assertIn("at most one of place_path or place_id",
                      caught.exception.message)

    def test_universe_id_is_refused_for_launch(self):
        with self.assertRaises(es.ToolError) as caught:
            self._call({"action": "launch", "headless": True, "universe_id": 0})
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")
        self.assertIn("universe_id applies only to action='launch_uri'",
                      caught.exception.message)

    def test_headless_forwards_arguments_and_returns_result(self):
        calls = []

        async def fake_launch(place=None, *, place_id=None, headless=False):
            calls.append((place, place_id, headless))
            return {"launched": True, "studio_id": "sid-h", "headless": headless}

        with mock.patch.object(inst, "launch_instance", fake_launch):
            result = json.loads(
                self._call({"action": "launch", "headless": True,
                            "place_id": 95206881})["content"][0]["text"]
            )
            noplace = json.loads(
                self._call({"action": "launch", "headless": True})["content"][0]["text"]
            )
        self.assertEqual(
            calls,
            [(None, 95206881, True), (None, None, True)],
        )
        self.assertEqual(result["headless"], True)
        self.assertEqual(noplace["headless"], True)


class RegistryPassThrough(unittest.TestCase):
    def test_headless_fields_survive_list_instances(self):
        class Client:
            async def list_studios(self):
                return [{
                    "id": "sid-h", "name": None, "headless": True,
                    "mode": "Unavailable", "state": "Place is not open",
                    "file": None, "placeId": 95206881, "universeId": 28220420,
                }]

        with tempfile.TemporaryDirectory() as folder:
            result = asyncio.run(
                registry.list_instances(
                    Client(), refresh=False, path=os.path.join(folder, "r.json")
                )
            )
        row = result["instances"][0]
        self.assertEqual(
            (row["headless"], row["mode"], row["state"], row["file"], row["universe_id"]),
            (True, "Unavailable", "Place is not open", None, 28220420),
        )


if __name__ == "__main__":
    unittest.main()