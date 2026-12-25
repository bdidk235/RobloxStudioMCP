import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / ".github/workflows/ci.yml"
PROBE = ROOT / ".github/workflows/studio-bundle-probe.yml"
FIND_UNUSED = ROOT / "contract/find_unused_python.py"
EXTENSIONS = ROOT / "python/src/roblox_studio_mcp/extended/extensions.py"
GREP = ROOT / "python/src/roblox_studio_mcp/extended/grep.py"
PLACES = ROOT / "python/src/roblox_studio_mcp/extended/places.py"
SNAPSHOT = ROOT / "python/src/roblox_studio_mcp/extended/snapshot.py"
WRITER = ROOT / "python/src/roblox_studio_mcp/extended/writer.py"


class ReviewW2IntegratedRegressions(unittest.TestCase):
    def test_m03_ci_declares_minimal_permissions(self):
        text = CI.read_text().split("jobs:")[0]
        self.assertIn("permissions:", text)
        self.assertIn("contents: read", text)

    def test_m04_probe_workflow_has_no_unneeded_checkout(self):
        text = PROBE.read_text()
        self.assertNotIn("actions/checkout", text)

    def test_l16_find_unused_python_no_duplicate_extra_root(self):
        text = FIND_UNUSED.read_text()
        self.assertNotIn('os.path.join(SRC, "roblox_studio_mcp", "skills")', text)

    def test_m18_game_tree_path_rejects_trailing_newline_and_controls(self):
        writer = WRITER.read_text()
        self.assertIn(r'_GAME_TREE_PATH_RE = re.compile(r"\Agame(\.[A-Za-z_][A-Za-z0-9_]*)+\Z")', writer)
        snapshot = SNAPSHOT.read_text()
        self.assertIn("path != path.strip() or any(c in path for c in \"\\n\\r\\t\")", snapshot)

    def test_m19_snapshot_escape_and_root_resolution(self):
        text = SNAPSHOT.read_text()
        self.assertIn("%03d", text)
        self.assertNotIn('return "\\" .. string.byte(c)', text)
        # Root resolution must handle bare "game" and strip only the leading
        # "game." prefix (not later segments named "game").
        self.assertIn('if rest == "game" then', text)
        self.assertIn('if rest:sub(1, 5) == "game." then', text)

    def test_h01_places_clears_cookie_on_cross_host_redirect(self):
        text = PLACES.read_text()
        self.assertIn('headers.pop("Cookie", None)', text)
        self.assertIn('cookie = None', text)

    def test_extensions_outside_allowed_still_enforces_file_and_size(self):
        text = EXTENSIONS.read_text()
        self.assertIn('if confinement_allows_outside():', text)
        self.assertIn('if resolved.exists() and not resolved.is_file():', text)
        self.assertIn('if size > MAX_FILE_BYTES:', text)

    def test_grep_root_normalizes_game_prefix(self):
        text = GREP.read_text()
        self.assertIn('def norm(p: str) -> str:', text)
        self.assertIn('p = norm(path)', text)
        self.assertIn('r = norm(root)', text)


if __name__ == "__main__":
    unittest.main()
