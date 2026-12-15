"""A frozen machine map must leave Hermes memory; everything else must stay.

Runs standalone (`python TESTS/test_hermes_memory.py`) and under pytest.
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "TOOLS"))

import hermes_memory as hm  # noqa: E402

SEP = hm.SEPARATOR
PACK = ["<!-- UABS-PACK:skyrim -->",
        "Skyrim pack: Start every substantial task with the router.",
        "Skyrim pack > Ownership of tooling: doing other work, leave it off. <!-- /UABS-PACK:skyrim -->"]
FROZEN = ["Skyrim pack > Ownership of tooling: <!-- UABS-PROFILE -->",
          "Skyrim pack > Machine map (generated 2026-01-01 by the bundle installer): This bundle: C:\\Old\\Bundle",
          "Skyrim pack > Machine map (generated 2026-01-01 by the bundle installer): Python: C:\\Old\\python.exe",
          "Skyrim pack > Machine map (generated 2026-01-01 by the bundle installer): <!-- /UABS-PROFILE -->"]
AFTER = ["Skyrim pack > Personal working agreements: Inspect the project before editing."]
OWN = ["The user prefers metric units.", "Project Alpha: its build needs the 2022 toolset.\nSecond line."]


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class Classify(unittest.TestCase):
    def test_every_frozen_bundle_block_and_its_section_go_and_own_memories_stay(self):
        kept, dropped = hm.classify(SEP.join(PACK + FROZEN + AFTER + OWN))
        self.assertEqual(dropped, PACK + FROZEN + AFTER)
        self.assertEqual(kept, [hm.POINTER] + OWN)

    def test_the_preamble_and_working_agreements_blocks_are_frozen_imports_too(self):
        pwa = ["Operator > Personal working agreements: <!-- personal-working-agreements:start -->",
               "Operator > Personal working agreements: Inspect before editing.",
               "Operator > Personal working agreements: <!-- personal-working-agreements:end -->",
               "Operator > Personal working agreements: STYLE / ECONOMY: an old preamble line."]
        pre = ["<!-- UABS-PREAMBLE --> You are the user's assistant.", "Old contract line. <!-- /UABS-PREAMBLE -->"]
        kept, dropped = hm.classify(SEP.join(pwa + pre + OWN))
        self.assertEqual(dropped, pwa + pre)
        self.assertEqual(kept, [hm.POINTER] + OWN)

    def test_the_claude_agent_team_block_is_a_frozen_import_too(self):
        team = ["Agents > Agent team: <!-- agent-team:start -->",
                "Agents > Agent team: Build with implementer by default.",
                "Agents > Agent team: <!-- agent-team:end -->"]
        kept, dropped = hm.classify(SEP.join(team + OWN))
        self.assertEqual(dropped, team)
        self.assertEqual(kept, [hm.POINTER] + OWN)

    def test_an_existing_pointer_is_not_repeated(self):
        kept, dropped = hm.classify(SEP.join([hm.POINTER] + PACK + OWN))
        self.assertEqual(dropped, PACK)
        self.assertEqual(kept, [hm.POINTER] + OWN)

    def test_the_pointer_names_the_live_file_and_carries_no_marker(self):
        self.assertIn("MACHINE-MAP.md", hm.POINTER)
        self.assertEqual(hm.classify(hm.POINTER)[1], [], "a cleaned file is not found again")

    def test_a_file_without_bundle_markers_is_never_touched(self):
        text = SEP.join(AFTER + OWN + ["Machine map: I drew one by hand"])
        kept, dropped = hm.classify(text)
        self.assertEqual(dropped, [])
        self.assertEqual(SEP.join(kept), text)

    def test_a_block_that_never_closes_is_left_alone(self):
        text = SEP.join(PACK[:2] + FROZEN[:2] + OWN)
        kept, dropped = hm.classify(text)
        self.assertEqual(dropped, [])
        self.assertEqual(SEP.join(kept), text)

    # Installed instruction files carry no marker lines; the instruction ledger
    # records each block's first and last line instead.
    def test_an_unmarked_import_is_found_by_the_ledger_lines(self):
        anchors = [("# Operator profile (private; this PC only)", "- Python: C:\\Old\\python.exe")]
        prof = ["Operator profile (private; this PC only) > Machine map: This bundle: C:\\Old\\Bundle",
                "Operator profile (private; this PC only) > Machine map: Python: C:\\Old\\python.exe"]
        kept, dropped = hm.classify(SEP.join(prof + OWN), anchors)
        self.assertEqual(dropped, prof)
        self.assertEqual(kept, [hm.POINTER] + OWN)
        self.assertEqual(hm.classify(SEP.join(prof + OWN))[1], [], "without the ledger these are the agent's own")

    def test_an_unmarked_block_without_its_last_line_is_left_alone(self):
        anchors = [("First output token is the work itself.", "Last contract line.")]
        text = SEP.join(["Rules: First output token is the work itself."] + OWN)
        kept, dropped = hm.classify(text, anchors)
        self.assertEqual(dropped, [])
        self.assertEqual(SEP.join(kept), text)

    def test_ledger_lines_come_from_instruction_blocks_json(self):
        with tempfile.TemporaryDirectory() as folder:
            doc = {"schema": 1, "files": {"c:\\x\\claude.md": {"path": "C:\\x\\CLAUDE.md", "blocks": [
                {"name": "UABS-PROFILE", "first": "# A", "last": "z"}, {"name": "UABS-PREAMBLE", "first": "", "last": "y"}]}}}
            path = write(os.path.join(folder, "instruction-blocks.json"), json.dumps(doc))
            self.assertEqual(hm.ledger_anchors(path), [("# A", "z")])
            self.assertEqual(hm.ledger_anchors(os.path.join(folder, "missing.json")), [])


class Fix(unittest.TestCase):
    def test_every_profile_is_fixed_with_a_backup_and_a_second_run_is_quiet(self):
        with tempfile.TemporaryDirectory() as home:
            original = SEP.join(PACK + FROZEN + AFTER) + "\n"
            default = write(os.path.join(home, "memories", "MEMORY.md"), original)
            mixed = write(os.path.join(home, "profiles", "code", "memories", "MEMORY.md"),
                          SEP.join(FROZEN + OWN) + "\n")
            user = write(os.path.join(home, "profiles", "code", "memories", "USER.md"), "Likes short answers.\n")
            no_ledger = os.path.join(home, "no-ledger.json")
            self.assertEqual(hm.main(["--home", home, "--ledger", no_ledger]), 1, "a report with findings is not a pass")
            self.assertEqual(hm.main(["--home", home, "--ledger", no_ledger, "--fix"]), 0)
            self.assertEqual(read(default), hm.POINTER + "\n")
            self.assertEqual(read(mixed), SEP.join([hm.POINTER] + OWN) + "\n")
            self.assertEqual(read(user), "Likes short answers.\n")
            self.assertNotIn("C:\\Old", read(default))
            backups = [name for name in os.listdir(os.path.dirname(default)) if ".before-import-cleanup-" in name]
            self.assertEqual(len(backups), 1)
            self.assertEqual(read(os.path.join(os.path.dirname(default), backups[0])), original)
            self.assertEqual(hm.main(["--home", home, "--ledger", no_ledger]), 0)

    def test_hermes_trash_folder_is_never_read_or_fixed(self):
        with tempfile.TemporaryDirectory() as home:
            trashed = write(os.path.join(home, "profiles", ".deleted", "memories", "MEMORY.md"),
                            SEP.join(FROZEN + OWN) + "\n")
            self.assertNotIn(trashed, hm.memory_files(home))

    def test_a_missing_home_is_not_an_error(self):
        self.assertEqual(hm.main(["--home", os.path.join(tempfile.gettempdir(), "no-hermes-here-uabs")]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
