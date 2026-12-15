"""Routing stays single-owner, and the retired opt-in packs never come back.

The risk Phase 2 introduces is duplicate methodology: two skills that both claim
"review this" or "plan this". These tests pin one owner per scenario. Since 9.0.0
the twelve skills that were opt-in `pocock-*` / `addy-*` packs are canonical
references, so each owner must route to its reference and no tree may ship a
prefixed copy that competes with it.
"""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANONICAL = ROOT / "_CANONICAL-SKILLS"
COMPANIONS = json.loads((ROOT / "BUNDLED-TOOLS" / "COMPANIONS.json").read_text(encoding="utf-8"))

# One owner per scenario: the skill an agent should reach for, and the files that
# must exist for that claim to be true.
OWNERS = {
    "bugfix": ["systematic-debugging", "diagnosing-superpowers"],
    "feature": ["writing-plans", "executing-plans", "coding-discipline"],
    "security": ["reliability-engineering"],
    "performance": ["reliability-engineering"],
    "telemetry": ["reliability-engineering"],
    "api-design": ["software-design"],
    "spec": ["software-design"],
    "context": ["token-efficiency"],
    "diagram": ["diagram-design"],
    "community-signal": ["research-verification"],
    "frontend": ["impeccable", "popular-web-designs"],
    "game": ["game-dev-starter", "workspace-organization", "capability-profiles"],
    "docs": ["release-checklist", "mod-presentation"],
    "autonomous": ["coding-discipline", "executing-plans", "state-resumption"],
}

# Where each adapted (or original) guide lives; the owner's SKILL.md must name it,
# or nothing loads it.
OWNER_REFERENCES = {
    "software-design": ["domain-modeling.md", "module-design.md", "api-and-interface-design.md",
                        "spec-writing.md", "deprecation-and-migration.md", "triage.md", "retro.md",
                        "writing-for-agents.md"],
    "reliability-engineering": ["security-hardening.md", "performance-optimization.md",
                                "observability-instrumentation.md"],
    "token-efficiency": ["context-engineering.md"],
    "research-verification": ["recent-community-signal.md"],
    "diagram-design": ["layout-and-style.md", "mermaid.md", "svg-html.md"],
}


def desc(name):
    text = (CANONICAL / name / "SKILL.md").read_text(encoding="utf-8-sig", errors="replace")
    m = re.search(r"(?m)^description:\s*(.+)$", text)
    return (m.group(1) if m else "").strip()


class RoutingTests(unittest.TestCase):
    def test_every_scenario_has_its_owner(self):
        for scenario, owners in OWNERS.items():
            found = [o for o in owners if (CANONICAL / o / "SKILL.md").is_file()]
            self.assertTrue(found, "no owner skill for %s" % scenario)

    def test_owners_route_to_the_adapted_references(self):
        for owner, refs in OWNER_REFERENCES.items():
            router = (CANONICAL / owner / "SKILL.md").read_text(encoding="utf-8-sig", errors="replace")
            for ref in refs:
                with self.subTest(owner=owner, ref=ref):
                    self.assertTrue((CANONICAL / owner / "references" / ref).is_file())
                    self.assertIn("references/" + ref, router, "%s does not point at %s" % (owner, ref))

    def test_retired_pack_names_are_not_shipped(self):
        names = [p.name for p in CANONICAL.iterdir() if p.is_dir()]
        leaked = [n for n in names if n.startswith(("pocock-", "addy-"))]
        self.assertEqual(leaked, [], "the skill tree carries a retired opt-in pack copy")
        self.assertFalse((ROOT / "TOOLS" / "recommended_skills.py").exists(),
                         "the opt-in pack installer is back; its twelve skills are canonical now")

    def test_no_duplicate_skill_names_across_canonical_tree(self):
        names = [p.name.lower() for p in CANONICAL.iterdir() if (p / "SKILL.md").is_file()]
        self.assertEqual(len(names), len(set(names)), "two canonical skills share a name")

    def test_recommended_entries_are_detect_only(self):
        for name, entry in COMPANIONS["recommended"].items():
            for forbidden in ("install", "update", "doctor", "how"):
                self.assertNotIn(forbidden, entry, "%s declares an install step" % name)
            self.assertRegex(entry["pin"], r"^[0-9a-f]{40}$", name)
            self.assertTrue(entry.get("docs"), name)
            self.assertTrue((ROOT / entry["docs"]).is_file(), entry["docs"])

    def test_skill_metadata_is_usable(self):
        # Valid frontmatter and a description short enough to be a pointer rather than
        # a prompt: length is the part a machine can check without judging prose.
        bad = []
        for skill in CANONICAL.iterdir():
            md = skill / "SKILL.md"
            if not md.is_file():
                continue
            text = md.read_text(encoding="utf-8-sig", errors="replace")
            m = re.search(r"(?m)^description:\s*(.+)$", text)
            if not m or not m.group(1).strip() or len(m.group(1)) > 600:
                bad.append(skill.name)
        self.assertEqual(bad, [], "skills with missing or oversized descriptions: %s" % bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
