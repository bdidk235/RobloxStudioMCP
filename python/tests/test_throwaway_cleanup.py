"""Temp place copies are owned and guarded.

``make_throwaway_place`` copies a cached/downloaded place to a
``roblox-studio-*.rbxl`` temp file that Studio holds open while it runs, so
nothing here can delete it at exit: the exit is unobservable without a process
handle, and on Windows the remove fails while Studio holds the file. The policy
is therefore explicit rather than automatic - the caller removes its copy with
``cleanup_throwaway_place`` when done. The guard is the load-bearing part: a
cleanup call must never remove a file this project did not make.
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from roblox_studio_mcp.extended import instance as inst  # noqa: E402


def _source_file(directory):
    source = os.path.join(directory, "Baseplate-source.rbxl")
    with open(source, "wb") as handle:
        handle.write(b"stub-place")
    return source


def _cached(source, cached=True):
    return mock.patch.object(
        inst._places, "ensure_place", return_value=(source, cached)
    )


class MakeThrowawayPlace(unittest.TestCase):
    def test_copy_failure_removes_partial_temp_file(self):
        with tempfile.TemporaryDirectory() as home:
            source = _source_file(home)
            created = {}

            real_mkstemp = tempfile.mkstemp

            def tracked_mkstemp(*args, **kwargs):
                handle, path = real_mkstemp(*args, **kwargs)
                created["path"] = path
                return handle, path

            with _cached(source):
                with mock.patch.object(inst.tempfile, "mkstemp", side_effect=tracked_mkstemp):
                    with mock.patch.object(inst.shutil, "copyfile", side_effect=OSError("disk full")):
                        with self.assertRaises(OSError):
                            inst.make_throwaway_place()
            self.assertIn("path", created)
            self.assertFalse(os.path.exists(created["path"]))

    def test_copy_lands_in_the_temp_dir_with_the_guarded_name(self):
        with tempfile.TemporaryDirectory() as home:
            source = _source_file(home)
            with _cached(source) as ensured:
                made = inst.make_throwaway_place()
            try:
                ensured.assert_called_once_with(inst.DEFAULT_PLACE_ID)
                self.assertIsInstance(made, str, made)
                self.assertEqual(
                    os.path.dirname(os.path.abspath(made)),
                    os.path.abspath(tempfile.gettempdir()),
                    made,
                )
                name = os.path.basename(made)
                self.assertTrue(name.startswith(inst.THROWAWAY_PREFIX), name)
                self.assertTrue(name.endswith(inst.THROWAWAY_SUFFIX), name)
                with open(made, "rb") as handle:
                    self.assertEqual(handle.read(), b"stub-place")
            finally:
                inst.cleanup_throwaway_place(made)
            self.assertFalse(os.path.exists(made))

    def test_missing_baseplate_raises_before_touching_temp(self):
        failure = inst.PlaceDownloadError(
            "CAPABILITY_DENIED", "Roblox requires authentication"
        )
        with mock.patch.object(
            inst._places, "ensure_place", side_effect=failure
        ):
            with self.assertRaises(inst.PlaceDownloadError):
                inst.make_throwaway_place()

    def test_custom_place_id_is_forwarded(self):
        with tempfile.TemporaryDirectory() as home:
            source = _source_file(home)
            with _cached(source) as ensured:
                made = inst.make_throwaway_place(95206881)
            try:
                ensured.assert_called_once_with(95206881)
            finally:
                inst.cleanup_throwaway_place(made)

    def test_info_reports_downloaded_vs_cached(self):
        with tempfile.TemporaryDirectory() as home:
            source = _source_file(home)
            with _cached(source, cached=False):
                info = inst.make_throwaway_place_info(555)
            try:
                self.assertEqual(info["place_id"], 555)
                self.assertEqual(info["source"], "downloaded")
                self.assertEqual(info["cache_path"], source)
                self.assertTrue(os.path.isfile(info["place_path"]))
            finally:
                inst.cleanup_throwaway_place(info["place_path"])

    def test_env_override_replaces_default_source_only(self):
        with tempfile.TemporaryDirectory() as home:
            source = _source_file(home)
            with mock.patch.dict(os.environ, {inst.BASEPLATE_ENV: source}):
                with mock.patch.object(
                    inst._places, "ensure_place"
                ) as ensured:
                    made = inst.make_throwaway_place()
                try:
                    ensured.assert_not_called()
                    with open(made, "rb") as handle:
                        self.assertEqual(handle.read(), b"stub-place")
                finally:
                    inst.cleanup_throwaway_place(made)
            with mock.patch.dict(os.environ, {inst.BASEPLATE_ENV: source}):
                with _cached(source) as ensured:
                    made = inst.make_throwaway_place(777)
                    try:
                        ensured.assert_called_once_with(777)
                    finally:
                        inst.cleanup_throwaway_place(made)

    def test_every_call_mints_a_name_no_other_call_can_have(self):
        """Two copies are two *names*, and that is load-bearing, not incidental.

        A pooled or recycled scratch path was proposed to bound the file count and
        **analysed out** (see ``TODO.md``, *the §0 pooled-scratch proposal was
        analysed and REJECTED*). The invariant it would have broken is this one:
        for a file launch the mesh name **is** the opened file's basename
        (``logid.match_mesh_name:1167-1189``), so ``resolve_pid_for_studio`` - the
        front door of the destructive ``stop`` action - resolves a place name to
        exactly one PID only while no two live Studios share it. Measured: two
        Studios on one path return **2** candidates and set ``needs_console_write``;
        two Studios on two unique paths return **1**, exactly. Unique-per-call is
        what keeps ``stop`` off its console-token last resort.

        Replace a pool with this test failing and the cost is yours to argue.
        """
        with tempfile.TemporaryDirectory() as home:
            source = _source_file(home)
            with _cached(source):
                made = [inst.make_throwaway_place() for _ in range(25)]
            try:
                names = [os.path.basename(path) for path in made]
                self.assertEqual(len(set(names)), len(names), names)
            finally:
                for path in made:
                    inst.cleanup_throwaway_place(path)


class CleanupThrowawayPlace(unittest.TestCase):
    def test_removes_its_own_copy_and_reports_true(self):
        with tempfile.TemporaryDirectory() as home:
            source = _source_file(home)
            with _cached(source):
                made = inst.make_throwaway_place()
            self.assertTrue(inst.cleanup_throwaway_place(made))
            self.assertFalse(os.path.exists(made))

    def test_second_remove_reports_false_without_raising(self):
        with tempfile.TemporaryDirectory() as home:
            source = _source_file(home)
            with _cached(source):
                made = inst.make_throwaway_place()
            self.assertTrue(inst.cleanup_throwaway_place(made))
            self.assertFalse(inst.cleanup_throwaway_place(made))

    def test_refuses_a_foreign_name_in_the_temp_dir(self):
        foreign = os.path.join(
            tempfile.gettempdir(), "not-a-throwaway-place.rbxl")
        with open(foreign, "wb") as handle:
            handle.write(b"do not touch")
        try:
            self.assertFalse(inst.cleanup_throwaway_place(foreign))
            self.assertTrue(os.path.exists(foreign))
        finally:
            os.remove(foreign)

    def test_refuses_a_matching_name_outside_the_temp_dir(self):
        with tempfile.TemporaryDirectory() as elsewhere:
            planted = os.path.join(
                elsewhere, inst.THROWAWAY_PREFIX + "keep" + inst.THROWAWAY_SUFFIX)
            with open(planted, "wb") as handle:
                handle.write(b"do not touch")
            self.assertFalse(inst.cleanup_throwaway_place(planted))
            self.assertTrue(os.path.exists(planted))


if __name__ == "__main__":
    unittest.main()