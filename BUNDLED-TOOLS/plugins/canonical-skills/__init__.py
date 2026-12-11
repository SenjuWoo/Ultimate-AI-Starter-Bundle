"""First-turn skill check for Hermes that names the profile's own installed skills.

Injects the profile's ``using-superpowers`` skill text on a session's first turn, and again after a
compaction drops it, and tells the model to load skills by the names in its skills index. Registers
no skills of its own, so every ``skill_view`` call lands on the copy installed in the profile.

Stays silent while the upstream ``superpowers`` plugin is enabled: that plugin injects its own
bootstrap, and two bootstraps with different loading instructions are worse than either one.
"""
import json
import logging
import os
import re

MARKER = "canonical-skills bootstrap for hermes"
logger = logging.getLogger(__name__)


def _home() -> str:
    try:
        from hermes_constants import get_hermes_home
        return str(get_hermes_home())
    except Exception:
        return os.environ.get("HERMES_HOME", "")


def _superpowers_enabled() -> bool:
    try:
        from hermes_cli.config import load_config_readonly
        enabled = ((load_config_readonly() or {}).get("plugins") or {}).get("enabled") or []
    except Exception:
        return False
    return any(str(name).split("/")[0] == "superpowers" for name in enabled)


def _build_bootstrap(skill_md: str) -> str:
    with open(skill_md, encoding="utf-8") as fh:
        body = fh.read()
    body = re.sub(r"\A---\n[\s\S]*?\n---\n", "", body)  # frontmatter
    body = re.sub(r"\n---\s*\n+## Bundle note[\s\S]*\Z", "", body)  # installer note, not guidance
    # Points at per-harness reference files; the one Hermes fact that matters is stated below.
    body = re.sub(r"## Platform Adaptation[\s\S]*?(?=\n## |\Z)", "", body)
    return (
        "<EXTREMELY_IMPORTANT>\n"
        f"{MARKER}\n\n"
        "The using-superpowers skill is included below and is already loaded for this session. "
        "Follow it now. Do not load using-superpowers again.\n\n"
        f"{body.strip()}\n\n"
        "## Loading skills on Hermes\n\n"
        'Load a skill with `skill_view("name")`, using the name exactly as the skills index in your '
        "system prompt lists it.\n"
        "</EXTREMELY_IMPORTANT>"
    )


def _history_has_marker(history) -> bool:
    if not history:
        return False
    try:
        blob = json.dumps(history, default=str)
    except Exception:
        blob = str(history)
    return MARKER in blob


def register(ctx):
    if _superpowers_enabled():
        logger.info("canonical-skills: superpowers plugin is enabled; leaving the bootstrap to it")
        return
    skill_md = os.path.join(_home(), "skills", "using-superpowers", "SKILL.md")
    if not os.path.isfile(skill_md):
        logger.warning("canonical-skills: %s not found; no first-turn skill check in this profile", skill_md)
        return
    bootstrap = _build_bootstrap(skill_md)

    def pre_llm_call(conversation_history=None, is_first_turn=None, platform=None, **kwargs):
        if platform == "subagent":  # a child gets a self-contained brief, not the controller's skill check
            return None
        if is_first_turn:
            return {"context": bootstrap}
        # A compaction summarises the first user message away; put the check back once it is gone.
        if conversation_history is not None and not _history_has_marker(conversation_history):
            return {"context": bootstrap}
        return None

    ctx.register_hook("pre_llm_call", pre_llm_call)
