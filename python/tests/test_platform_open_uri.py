"""The two causes of one Windows OSError, separated offline.

os.startfile raises the same error whether a URI scheme has no handler at all
or a handler whose executable was deleted after it was registered, and the
recoveries are opposite: install Studio, or repair the handler. The second is
checkable - resolve the registered command and test the path - so it is checked
here with the registry read and startfile both faked.

**Nothing in this file has run on Windows.** The branching and the command
parsing are exercised; the registry read is not, because this host has no
winreg. That limit is recorded rather than implied: test_the_probe_answers_
unknown_without_a_registry pins the inert path.
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from roblox_studio_mcp.extended import platform  # noqa: E402
from roblox_studio_mcp.extended.errors import (  # noqa: E402
    CAPABILITY_DENIED,
    LAUNCH_FAILED,
    NOT_FOUND,
    UNKNOWN,
    ToolError,
)

SCHEME = "roblox-studio"
URI = "roblox-studio:1+task:EditPlace+placeId:1"
COMMAND_KEY = SCHEME + "\\shell\\open\\command"
STARTFILE_ERROR = OSError(
    1155, "No application is associated with the specified file for this operation"
)


class _Key:
    def __init__(self, values):
        self.values = values

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


class FakeWinreg:
    """Enough of winreg to prove the key path and the default-value read.

    fail_with is raised for every open, which models an access-denied read -
    the case that must answer "could not tell" rather than "not registered".
    """

    HKEY_CLASSES_ROOT = "HKCR"

    def __init__(self, table, fail_with=None):
        self.table = dict(table)
        self.fail_with = fail_with
        self.opened = []

    def OpenKey(self, root, path, *_args, **_kwargs):
        self.opened.append((root, path))
        if self.fail_with is not None:
            raise self.fail_with
        if path not in self.table:
            raise FileNotFoundError(2, "The system cannot find the file specified")
        return _Key({"": self.table[path]})

    @staticmethod
    def QueryValueEx(handle, name):
        value = handle.values.get(name)
        if value is None:
            # A key with no default value, which is what an unregistered scheme
            # looks like when the key itself exists (an OpenWith entry, say).
            raise FileNotFoundError(2, "The system cannot find the file specified")
        return value, 1


class CommandHead(unittest.TestCase):
    """Splitting an executable out of a registered command string."""

    def test_a_quoted_command_ends_at_the_closing_quote(self):
        self.assertEqual(
            platform._command_exe('"C:\\path with space\\Studio.exe" "%1"'),
            "C:\\path with space\\Studio.exe",
        )

    def test_an_unquoted_path_with_spaces_is_cut_at_the_placeholder(self):
        """The case no whitespace split can solve: an unquoted command whose
        path contains spaces. Only the %1 placeholder separates them."""
        self.assertEqual(
            platform._command_exe("C:\\path with space\\Studio.exe %1"),
            "C:\\path with space\\Studio.exe",
        )

    def test_a_bare_path_is_the_whole_string(self):
        self.assertEqual(
            platform._command_exe("C:\\path\\Studio.exe"), "C:\\path\\Studio.exe"
        )

    def test_unreadable_heads_are_none_not_empty_strings(self):
        for command in ("", "   ", '"unterminated'):
            self.assertIsNone(platform._command_exe(command), repr(command))


class TheRegistryProbe(unittest.TestCase):
    def _handler(self, table, fail_with=None):
        fake = FakeWinreg(table, fail_with)
        with mock.patch.object(platform, "winreg", fake), \
                mock.patch.object(platform, "is_windows", return_value=True):
            return platform.uri_handler(SCHEME), fake

    def test_it_reads_the_scheme_command_key_and_its_default_value(self):
        handler, fake = self._handler({COMMAND_KEY: "C:\\Studio.exe"})
        self.assertEqual(
            fake.opened, [(FakeWinreg.HKEY_CLASSES_ROOT, COMMAND_KEY)]
        )
        self.assertIs(handler["registered"], True)
        # spelling-ok: a registry command string, not a path that resolves on
        # the host running this test.
        # spelling-ok: a registry command string, never resolved on disk
        self.assertEqual(handler["exe"], "C:\\Studio.exe")

    def test_a_registered_handler_reports_whether_its_executable_exists(self):
        """The checkable half: registered, and the path it names is gone."""
        with tempfile.NamedTemporaryFile(suffix=".exe") as present:
            handler, _ = self._handler(
                {COMMAND_KEY: '"%s" "%%1"' % present.name}
            )
            self.assertTrue(handler["exe_exists"], handler)

        gone, _ = self._handler({COMMAND_KEY: '"C:\\nowhere\\Studio.exe" "%1"'})
        self.assertIs(gone["exe_exists"], False, gone)

    def test_a_missing_key_is_a_real_unregistered_answer(self):
        handler, _ = self._handler({})
        self.assertIs(handler["registered"], False)
        self.assertIsNone(handler["exe"])

    def test_an_unreadable_registry_is_not_reported_as_unregistered(self):
        """Access denied and "nothing registered" send a caller to different
        fixes, so an unreadable key answers "could not tell"."""
        handler, _ = self._handler({}, fail_with=PermissionError(5, "denied"))
        self.assertIsNone(handler["registered"])

    def test_a_key_with_no_default_value_is_unregistered(self):
        handler, _ = self._handler({COMMAND_KEY: None})
        self.assertIs(handler["registered"], False)


class OffWindows(unittest.TestCase):
    def test_the_probe_answers_unknown_without_a_registry(self):
        with mock.patch.object(platform, "is_windows", return_value=False):
            handler = platform.uri_handler(SCHEME)
        self.assertIsNone(handler["registered"])

    def test_the_uri_route_stays_refused(self):
        with mock.patch.object(platform, "is_windows", return_value=False):
            with self.assertRaises(ToolError) as caught:
                platform.open_uri(URI)
        self.assertEqual(caught.exception.code, CAPABILITY_DENIED)


def _handler(registered, command=None, exe=None, exe_exists=None):
    return {
        "registered": registered,
        "command": command,
        "exe": exe,
        "exe_exists": exe_exists,
    }


class TheErrorIsGraded(unittest.TestCase):
    """One OSError, three answers, each naming the fix its cause needs."""

    def _raises(self, handler, error=STARTFILE_ERROR):
        with mock.patch.object(platform, "is_windows", return_value=True), \
                mock.patch.object(platform.os, "startfile", create=True,
                                  side_effect=error), \
                mock.patch.object(platform, "uri_handler", return_value=handler):
            with self.assertRaises(ToolError) as caught:
                platform.open_uri(URI)
        return caught.exception

    def test_an_unregistered_scheme_says_install(self):
        error = self._raises(_handler(False))
        self.assertEqual(error.code, NOT_FOUND)
        self.assertIn("install", error.message.lower())
        self.assertIn(COMMAND_KEY, error.message)
        self.assertIs(error.data["registered"], False)

    def test_a_handler_pointing_at_a_missing_file_says_repair(self):
        """The case the old code could not distinguish from a missing install.
        It names the path so the caller can check it themselves."""
        error = self._raises(
            _handler(True, command='"C:\\nowhere\\Studio.exe" "%1"',
                     exe="C:\\nowhere\\Studio.exe", exe_exists=False)
        )
        self.assertEqual(error.code, LAUNCH_FAILED)
        self.assertIn("repair", error.message.lower())
        # spelling-ok: the registry command string is echoed back verbatim; it
        # is not a path this host is expected to resolve.
        # spelling-ok: the message must quote the command it read; no file is touched
        self.assertIn("C:\\nowhere\\Studio.exe", error.message)
        self.assertIs(error.data["registered"], True)

    def test_a_registered_handler_that_exists_is_not_guessed_at(self):
        """Registered and present: the registry does not explain the failure, so
        the OS message is kept rather than being forced into one of the two."""
        error = self._raises(
            _handler(True, command='"C:\\Studio.exe"', exe="C:\\Studio.exe",
                     exe_exists=True)
        )
        self.assertEqual(error.code, UNKNOWN)
        self.assertIn("No application is associated", error.message)
        self.assertIs(error.data["exe_exists"], True)

    def test_an_unreadable_registry_is_not_guessed_at_either(self):
        error = self._raises(_handler(None))
        self.assertEqual(error.code, UNKNOWN)
        self.assertIsNone(error.data["registered"])

    def test_exe_exists_none_is_not_treated_as_missing(self):
        """"Could not read the command" must not send a caller to repair a
        handler nobody established was broken."""
        error = self._raises(_handler(True, command="", exe=None, exe_exists=None))
        self.assertEqual(error.code, UNKNOWN)
        self.assertNotIn("repair", error.message.lower())


class ASuccessfulHandoff(unittest.TestCase):
    def test_it_returns_and_hands_the_uri_over_once(self):
        with mock.patch.object(platform, "is_windows", return_value=True), \
                mock.patch.object(platform.os, "startfile", create=True) as started:
            platform.open_uri(URI)
        started.assert_called_once_with(URI)
