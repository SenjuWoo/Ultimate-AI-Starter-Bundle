"""The machine map's forge lines (lesson 2026-12-15, PROJECTS.md / MACHINE-MAP drift).

Forge rows come from the registry and each owner's in-repo uabs-companion.json
through `app_paths.py --json`, names only: a version written into the map goes
stale with the owner's next tag. Action verbs (start-vision loads a GPU model on
any argument, `--help` included) are listed apart from the CLIs `--help` is safe on.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "TOOLS" / "Build-MachineMap.ps1").read_text(encoding="utf-8")


class MachineMapForges(unittest.TestCase):
    def forge_block(self):
        start = SCRIPT.index("$forgeRows = ")
        return SCRIPT[start:SCRIPT.index("Add 'Repair a name or PATH'", start)]

    def test_forge_lines_carry_names_only(self):
        code = [line for line in self.forge_block().splitlines() if not line.lstrip().startswith("#")]
        self.assertIn("ForEach-Object { $_.name }", "\n".join(code))
        self.assertFalse([line for line in code if ".version" in line], "a forge version is written into the map")

    def test_action_verbs_are_listed_apart_from_help_safe_clis(self):
        block = self.forge_block()
        rx = re.search(r"\$actionRx = '([^']+)'", block).group(1)
        for name in ("start-vision", "stop-vision"):
            self.assertRegex(name, rx)
        for name in ("assetforge", "skyrim-forge", "hermes-vision", "rwforge"):
            self.assertNotRegex(name, rx)
        self.assertIn("'actions, no --help: '", block)

    def test_every_supported_app_is_on_the_map(self):
        # Antigravity was missing, so a session looked for a `gemini` command and called Gemini absent.
        common = (ROOT / "INSTALL-AIO.ps1").read_text(encoding="utf-8-sig")
        apps = re.findall(r"'(\w+)'", re.search(r"\$script:UabsAllProviders = @\(([^)]*)\)", common).group(1))
        self.assertGreaterEqual(len(apps), 6)
        block = SCRIPT[SCRIPT.index("$homes = @()"):SCRIPT.index("Add 'AI app homes'")]
        self.assertEqual([app for app in apps if f"@('{app}" not in block], [])

    def test_no_codebase_memory_section_is_generated(self):
        self.assertNotIn("CODEBASE-MEMORY", SCRIPT.upper().replace("CODEBASE-MEMORY-MCP", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
