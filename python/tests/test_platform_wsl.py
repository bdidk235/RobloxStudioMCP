"""WSL is not macOS: the host-side tables are Windows tables.

Measured 2026-12-02, driving the server from WSL: ``manage_instance action=list``
reported pid 74825 as the Studio, with role ``edit`` and the right place file, while
Windows had one Studio - 13352 - attached to the mesh. 74825 was the
``cmd.exe start`` launcher WSL had just spawned: with ``is_windows()`` false,
``process_rows`` took the macOS ``ps`` branch, and ``parse_ps_row`` matches any command line
that mentions the Studio binary. A ``stop`` resolved from that list would have killed
the launcher, not the Studio.

So WSL reads the Windows process, socket and liveness tables through
``powershell.exe`` - the same queries Windows uses - and never ``ps``/``lsof``.
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from roblox_studio_mcp.extended import platform  # noqa: E402

LAUNCHER_ROW = {
    "pid": 74825,
    "lstart": "Wed Dec  2 18:13:50 2026",
    "command_line": (
        "cmd.exe /c start C:\\Roblox\\RobloxStudioBeta.exe --task EditFile "
        "--localPlaceFile C:\\Temp\\launch-probe.rbxl"
    ),
}
CIM_ROW = {
    "ProcessId": 13352,
    "CreationDate": "/Date(1796145231000)/",
    "CommandLine": (
        "RobloxStudioBeta.exe --task EditFile --localPlaceFile "
        "C:\\Temp\\launch-probe.rbxl"
    ),
}


class Detection(unittest.TestCase):
    def test_windows_is_never_wsl(self):
        with mock.patch.object(platform, "is_windows", return_value=True):
            self.assertFalse(platform.is_wsl())

    def test_the_interop_variable_is_enough(self):
        with mock.patch.object(platform, "is_windows", return_value=False), \
                mock.patch.dict(os.environ, {"WSL_INTEROP": "/run/WSL/1_interop"}):
            self.assertTrue(platform.is_wsl(host_platform="linux"))

    def test_the_kernel_string_is_the_fallback(self):
        with mock.patch.object(platform, "is_windows", return_value=False), \
                mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch("builtins.open", mock.mock_open(read_data="Linux version 6.6.87.2-microsoft-standard-WSL2")):
            self.assertTrue(platform.is_wsl(host_platform="linux"))

    def test_a_plain_linux_kernel_is_not_wsl(self):
        with mock.patch.object(platform, "is_windows", return_value=False), \
                mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch("builtins.open", mock.mock_open(read_data="Linux version 6.8.0-generic")):
            self.assertFalse(platform.is_wsl(host_platform="linux"))

    def test_a_darwin_host_is_never_wsl(self):
        """The reason the guard exists: macOS also lacks a Windows table, and
        the ps branch is the right one there - it parses macOS rows."""
        with mock.patch.object(platform, "is_windows", return_value=False), \
                mock.patch.dict(os.environ, {"WSL_INTEROP": "/run/WSL/1_interop"}):
            self.assertFalse(platform.is_wsl(host_platform="darwin"))

    def test_the_powershell_name_crosses_the_boundary(self):
        with mock.patch.object(platform, "is_wsl", return_value=True):
            self.assertEqual(platform._powershell_exe(), "powershell.exe")
        with mock.patch.object(platform, "is_wsl", return_value=False):
            self.assertEqual(platform._powershell_exe(), "powershell")


class TheTablesComeFromWindows(unittest.TestCase):
    """Each primitive, with WSL forced and Linux commands booby-trapped."""

    def _wsl(self):
        return mock.patch.object(platform, "is_wsl", return_value=True)

    def test_process_rows_uses_the_cim_query_and_never_ps(self):
        ps = mock.patch.object(
            platform, "_powershell_json", return_value=[CIM_ROW]
        )
        with self._wsl(), \
                mock.patch.object(platform, "is_windows", return_value=False), \
                mock.patch.object(platform, "_process_rows_native") as native, \
                ps as powershell, \
                mock.patch.object(platform.subprocess, "run") as run:
            rows = platform.process_rows()

        native.assert_not_called()
        run.assert_not_called()
        self.assertIn("Get-CimInstance", powershell.call_args[0][0])
        self.assertEqual([row["pid"] for row in rows], [13352])
        self.assertIn("launch-probe.rbxl", rows[0]["command_line"])

    def test_the_launcher_is_not_a_studio(self):
        """The bug this file exists for: a ps row naming the Studio binary."""
        with self._wsl(), \
                mock.patch.object(platform, "is_windows", return_value=False), \
                mock.patch.object(platform, "_powershell_json", return_value=[CIM_ROW]), \
                mock.patch.object(
                    platform, "parse_ps_row", side_effect=lambda line: LAUNCHER_ROW
                ) as parser:
            rows = platform.process_rows()
        parser.assert_not_called()
        self.assertEqual([row["pid"] for row in rows], [13352])

    def test_mesh_holders_read_the_windows_socket_table(self):
        with self._wsl(), \
                mock.patch.object(platform, "is_windows", return_value=False), \
                mock.patch.object(
                    platform, "_powershell_json", return_value=[13352]
                ) as powershell, \
                mock.patch.object(platform.subprocess, "run") as run:
            holders = platform._mesh_holders_shell(platform.MESH_PORT)
        run.assert_not_called()
        self.assertIn("Get-NetTCPConnection", powershell.call_args[0][0])
        self.assertEqual(holders, {13352})

    def test_pid_alive_asks_windows_not_the_linux_table(self):
        with self._wsl(), \
                mock.patch.object(platform, "is_windows", return_value=False), \
                mock.patch.object(platform, "_pid_alive_windows", return_value=True) as alive, \
                mock.patch.object(platform.os, "kill") as kill:
            self.assertTrue(platform.pid_alive(13352))
        alive.assert_called_once_with(13352)
        kill.assert_not_called()

    def test_a_failed_query_is_empty_rather_than_invented(self):
        with self._wsl(), \
                mock.patch.object(platform, "is_windows", return_value=False), \
                mock.patch.object(platform, "_powershell_json", return_value=None), \
                mock.patch.object(platform.subprocess, "run") as run:
            self.assertEqual(platform.process_rows(), [])
        run.assert_not_called()
