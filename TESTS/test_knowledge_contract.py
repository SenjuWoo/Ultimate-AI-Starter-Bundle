"""The project-memory and vision contracts must stay wired to real files.

These are documentation contracts, so the failure this guards against is silent:
a template loses a file, a skill's pointer rots, or the vision contract stops
recording user corrections. Nothing here calls a model.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "PROJECT-TEMPLATE"


class ProjectTemplate(unittest.TestCase):
    def test_state_is_the_single_handoff_with_a_map(self):
        # 9.12.0: structure moved to PROJECT-MAP.md; STATE keeps progress and
        # points at the map instead of duplicating it. One home per fact.
        state = (TEMPLATE / "STATE.md").read_text(encoding="utf-8")
        for section in ("## Map", "## Commands", "## Known good", "## Dead ends", "## Handoff"):
            self.assertIn(section, state, f"STATE.md template lost {section}")
        self.assertIn("PROJECT-MAP.md", state, "STATE.md does not point at the structure map")
        self.assertIn("uabs map check", state, "STATE.md does not name the map check")
        self.assertNotIn("| Entry point |", state, "STATE.md duplicates the PROJECT-MAP file map")
        for rule in ("One home per fact", "Evidence, not vibes", "supersede, do not sprout"):
            self.assertIn(rule, state, f"STATE.md template lost the rule: {rule}")
        plan = (TEMPLATE / "PLAN.md").read_text(encoding="utf-8")
        for section in ("Must not change:", "## Decisions", "## Assumptions", "live rows only"):
            self.assertIn(section, plan, f"PLAN.md template lost {section}")
        for gone in ("MEMORY", "CURRENT.txt", "VALIDATION.md", ".cbmignore"):
            self.assertFalse((TEMPLATE / gone).exists(), f"{gone} is back in the template")

    def test_project_map_template_has_required_sections_and_rules(self):
        path = TEMPLATE / "PROJECT-MAP.md"
        self.assertTrue(path.is_file(), "the project template has no PROJECT-MAP.md")
        text = path.read_text(encoding="utf-8")
        for section in ("## Entry points", "## File map", "## Wiring", "## Commands", "## Edit here"):
            self.assertIn(section, text, f"PROJECT-MAP.md template lost {section}")
        self.assertIn("Last verified:", text)
        self.assertIn("uabs map check", text)
        self.assertIn("status log", text)
        self.assertIn("task list", text)
        self.assertIn("do not paste code", text.lower())
        template_check = ROOT / "_CANONICAL-SKILLS" / "project-map" / "SKILL.md"
        self.assertTrue(template_check.is_file())
        skill = template_check.read_text(encoding="utf-8")
        self.assertIn("uabs map init", skill)
        self.assertIn("uabs map check", skill)
        self.assertIn("references/research.md", skill)

    def test_vision_contract_records_corrections(self):
        vision = TEMPLATE / "VISION.md"
        self.assertTrue(vision.is_file(), "no persistent art-direction source of truth")
        text = vision.read_text(encoding="utf-8")
        self.assertIn("User corrections", text)
        self.assertIn("Approved and rejected", text)
        self.assertIn("still in force", text.lower(), "a correction has no way to stay binding")
        self.assertIn("Text alone cannot replace looking at the result", text)

    def test_state_links_vision_instead_of_duplicating_it(self):
        state = (TEMPLATE / "STATE.md").read_text(encoding="utf-8")
        self.assertIn("VISION.md", state)
        self.assertLess(state.lower().count("art-direction"), 3,
                        "STATE.md is copying the vision contract instead of linking it")

    def test_vision_template_carries_no_live_project_decision(self):
        # A template that ships one project's approved layout applies it to every
        # new project. The corrections table must start empty.
        text = (TEMPLATE / "VISION.md").read_text(encoding="utf-8")
        dated = [l for l in text.splitlines() if l.startswith("| 20")]
        self.assertEqual([], dated, f"a real correction is baked into the template: {dated}")
        self.assertNotIn("tunnel", text.lower(), "a specific game layout leaked into the template")


class SkillPointers(unittest.TestCase):
    def test_code_review_carries_an_advisory_concern_radar(self):
        text = (ROOT / "_CANONICAL-SKILLS" / "code-review-skill" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("## Concern radar (advisory)", text)
        self.assertIn("not a gate", text, "the radar must never become a blocker")

    def test_skill_creator_points_at_the_capture_checklist(self):
        skill = ROOT / "_CANONICAL-SKILLS" / "writing-skills" / "references" / "skill-creator"
        self.assertTrue((skill / "references" / "learning-capture.md").is_file())
        self.assertIn("references/learning-capture.md", (skill / "GUIDE.md").read_text(encoding="utf-8"))

    def test_no_canonical_skill_exceeds_the_ceiling(self):
        over = [p.parent.name for p in (ROOT / "_CANONICAL-SKILLS").glob("*/SKILL.md")
                if len(p.read_text(encoding="utf-8").splitlines()) > 500]
        self.assertEqual([], over, f"skills over 500 lines: {over}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
