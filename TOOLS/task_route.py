"""Suggest a workflow from prompt signals without overriding the requested outcome.

The bundle carries two methodologies: its own skills (which absorbed the Pocock and
Addy engineering guides as references of software-design, reliability-engineering and
token-efficiency) and Superpowers' long-run pipeline.
Asking a user to pick one is the wrong interface. This maps an ordinary request to
exactly one primary workflow plus the specialists the task genuinely needs, and it is a
lookup over named signals, not a model call - a cheap model gets the same answer as an
expensive one, and the decision can be tested.

    python TOOLS/task_route.py "add OAuth login with tests before merge"
    python TOOLS/task_route.py --json "..."
    python TOOLS/task_route.py --brief --provider hermes --stdin
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

# Signals. Order matters only for reporting; rules below decide what wins.
# "fix" alone is not a failure: "fix the typo" has nothing to debug.
RE_BUG = re.compile(r"\b(debug|bug|crash(?:es|ed|ing)?|traceback|regression|fails?|failing|broken|error)\b", re.I)
RE_FEATURE = re.compile(r"\b(add|build|implement|create|feature|support|new)\b", re.I)
RE_RESEARCH = re.compile(r"\b(research|compare|evaluate|investigate|survey|which .* better)\b", re.I)
RE_DOCS = re.compile(r"\b(readme|docs?|documentation|changelog|guide|release notes)\b", re.I)
RE_RELEASE = re.compile(r"\b(release|publish|ship|tag|deploy|version bump)\b", re.I)
RE_DESIGN = re.compile(r"\b(ui|frontend|design|layout|component|css|screenshot|mockup)\b", re.I)
RE_GAME = re.compile(r"\b(mods?|modding|skyrim|roblox|unity|unreal|ue ?[45]|godot|rimworld|minecraft|games?)\b", re.I)
RE_MOD = re.compile(r"\b(mods?|modding|modpack|bepinex|skse|load order)\b", re.I)
# Files and tools only one engine has. Wwise calls its sound packages .pck as well.
RE_GODOT_PROJECT = re.compile(r"\b(?:gdscript|project\.godot|[\w-]+\.(?:gd|gdshader|tscn))\b", re.I)
RE_GODOT_PACKED = re.compile(r"\b(?:gdre(?:[ -]?tools)?|gdsdecomp|godotpcktool|godot[- ]mod[- ]loader)\b"
                             r"|\b(?:decompil\w+|unpack\w*) (?:[\w-]+ ){0,4}godot\b"
                             r"|\brecover\w* (?:[\w-]+ ){0,4}(?:projects?|sources?|scripts?|code|assets?)\b(?=.*\bgodot\b)"
                             r"|\brecover\w* (?:[\w-]+ ){0,3}godot (?:projects?|sources?|scripts?|code|assets?)\b", re.I)
RE_PCK = re.compile(r"(?:\.|\b)pck\b", re.I)
RE_SOUND = re.compile(r"\b(?:wwise|audio|sounds?|voices?|music|wem|bnk|wav)\b", re.I)
RE_OWN = re.compile(r"\b(?:my|our) (?:[\w-]+ ){0,2}(?:godot|unity|unreal|game|project)\b|\bgodot project\b", re.I)
RE_PACKING = re.compile(r"\b(?:export\w*|build|package|ship)\b", re.I)
RE_UPROJECT = re.compile(r"\.uproject\b", re.I)
RE_UNREAL = re.compile(r"\bunreal\b|\bue ?[45](?:\.\d+)?\b", re.I)
# A game that is to accept mods is still one's own project. A mod that uses such an interface is a mod.
RE_MOD_SUPPORT = re.compile(r"\b(?:add|implement|build|design|create|write|make|give|plan)\w* (?:[\w'-]+ ){0,4}"
                            r"(?:mod(?:ding)?[- ](?:support|api)|moddable)\b", re.I)
RE_A_MOD = re.compile(r"\b(?:an?|the|this|my|our) (?:[\w-]+ ){0,3}(?:mod|plugin)\b(?![- ](?:support|api))|\bmods? (?:for|that|which)\b", re.I)
RE_TAKE_APART = re.compile(r"\b(?:decompil|unpack|datamin|rip)\w*\b"
                           r"|\bextract\w* (?:[\w-]+ ){0,3}(?:assets?|models?|textures?|sounds?|audio|music|files?|paks?|bundles?)\b", re.I)
RE_MAKE_IN = re.compile(r"\b(?:make|build|create|prototype|start)\b.*\b(?:in|with|using) (?:the )?(?:unity(?! catalog)|unreal|godot|roblox|ue ?[45])\b", re.I)
RE_BINARY = re.compile(r"\b(reverse[- ]engineer(?:ing)?|binary (?:format|analysis)|inspect (?:a |the )?binary)\b", re.I)
RE_ASSET = re.compile(r"\b(blender|3d (?:mesh|asset|model)s?|glb|gltf|fbx)\b", re.I)
ARTIFACTS = {
    "document": re.compile(r"\b(pdf|docx|word document|odt)\b", re.I),
    "table": re.compile(r"\b(xlsx?|csv|tsv|spreadsheet|workbook|excel|parquet)\b", re.I),
    "slides": re.compile(r"\b(pptx?|slide deck|powerpoint|presentation slides)\b", re.I),
    "media": re.compile(r"\b(mp4|mov|mkv|wav|flac|mp3|webm|video clip|audio track|"
                        r"(?:trim|transcode|subtitle|edit|mix|export|render) (?:the |a |an )?(?:video|audio))\b", re.I),
}
RE_SECURITY = re.compile(r"\b(auth|oauth|login|password|payment|pii|gdpr|owasp|secrets|privilege|security|vulnerab\w*)\b"
                         r"|\b(api[- ]?key|access[- ]token|bearer|credentials?|session token|(?:api|app|client|shared|webhook|signing) secret)\b"
                         r"|\b(harden(?:ing|ed)?|ssrf|xss|csrf|(?:sql |command )?injection|threat model\w*)\b", re.I)
# Canonical owners of the adapted engineering guides. Each names the reference the
# owner's router table points at (software-design, reliability-engineering,
# token-efficiency, diagram-design, research-verification); the cues follow those rows.
RE_SOFTWARE_DESIGN = re.compile(
    r"\b(?:api|endpoint|interface|schema)s? (?:design|contracts?|shape|versioning)\b"
    r"|\bdesign(?:ing)? (?:an? |the |our |its )?(?:[\w-]+ ){0,3}?"
    r"(?:apis?|endpoints?|interfaces?|schemas?|modules?|seams?|data model|domain model)\b"
    r"|\b(?:rest|graphql|grpc|http) (?:apis?|endpoints?)\b|\bpagination\b|\bidempotency[- ]keys?\b|\berror formats?\b"
    r"|\b(?:write|draft|turn [\w ]{1,40} into) (?:an? |the )?(?:spec|specification|prd|design doc)\b"
    r"|\b(?:glossary|ubiquitous language|domain model(?:ing)?|bounded contexts?|adrs?|architecture decision records?)\b"
    r"|\b(?:deprecat\w+|zombie code|strangler|expand[/ -]and[/ -]contract)\b"
    r"|\bsunset(?:ting)? (?:the |an? |our |this )?(?:old |legacy |v\d+ )?(?:apis?|endpoints?|features?|services?|systems?)\b"
    r"|\bzero[- ]downtime (?:schema |database )?migrations?\b"
    r"|\btriage (?:the |these |incoming |external )?(?:issues|prs|pull requests|bug reports)\b|\bagent brief\b"
    r"|\bretrospective\b|\bretro (?:on|of|for) (?:the |this |our |today'?s )?(?:session|sprint|work|task|run)\b"
    r"|\b(?:write|writing|prune|pruning|trim|trimming) (?:a |the |our |this )?(?:skill|skill\.md|agents\.md|claude\.md|pointer line)s?\b"
    r"|\bmodule (?:interfaces?|boundar(?:y|ies))\b|\bdeep(?:en(?:ing)?)? modules?\b", re.I)
RE_PERFORMANCE = re.compile(r"\b(slow(?:ness)?|performance|perf|latency|throughput|profil(?:ing|er)|bottlenecks?|"
                            r"n\+1|core web vitals|p9[059]|memory leak|speed (?:it |this |the \w+ )?up|"
                            r"performance budget)\b", re.I)
RE_TELEMETRY = re.compile(r"\b(telemetry|observability|opentelemetry|otel|instrument(?:ation|ing)?|metrics|"
                          r"(?:distributed )?tracing|structured logging|alert(?:ing)? rules?|runbooks?|slos?|error budget)\b",
                          re.I)
RE_CONTEXT = re.compile(r"\b(context engineering|rules? files?|(?:set ?up|organi[sz]e|structure|load) (?:the )?"
                        r"(?:agent'?s? |task )?context|(?:agent|model|ai) (?:keeps |kept )?(?:inventing|hallucinating|ignoring)|"
                        r"invent(?:s|ed|ing) (?:apis?|functions?|methods?)|hallucinat\w+ (?:apis?|functions?|imports?)|"
                        r"ignor(?:es|ed|ing) (?:our|the|project) conventions)\b", re.I)
RE_DIAGRAM = re.compile(r"\b(diagrams?|flow ?charts?|mermaid|swim ?lanes?|erd|entity[- ]relationship|"
                        r"state machine (?:diagram|chart)|plantuml|"
                        r"draw (?:the |an? )?(?:architecture|flow|sequence|dependency graph))\b", re.I)
RE_RECENT = re.compile(r"\b(what (?:are|is|were) (?:people|users|devs|developers|folks|everyone|the community|reddit) "
                       r"(?:saying|thinking|complaining)|(?:community|public) (?:sentiment|reaction|reception|opinion|buzz)|"
                       r"recent (?:reception|reactions?|sentiment|buzz|complaints)|reception of|"
                       r"how (?:was|is|has) [\w .-]{1,40} (?:been )?received)\b", re.I)
RE_BUILD = re.compile(r"\b(implement|build|code|coding|add|fix|refactor|migrate|ship|deploy)\b", re.I)
# The bare word "design" in an API or module request is not a UI change.
RE_UI = re.compile(r"\b(ui|frontend|layout|css|screenshot|mockup|page|screen|button|visual)\b", re.I)
# "token" alone is ambiguous: LLM token budgets are a cost topic, not a security one.
RE_TOKEN_COST = re.compile(r"\b(token (usage|budget|cost|count|limit|spend)|context (window|tokens)|"
                           r"tokens? per|prompt tokens|reduce tokens|cheaper tokens)\b", re.I)
# Work on what waits in the repository itself. Bare "issue" is too broad ("fix this
# issue" is a bug report to the agent, not GitHub work), so it needs a qualifier.
RE_GITHUB = re.compile(r"\b(pull requests?|PRs?|open issues|issues? #?\d+|issue (tracker|queue|list)|"
                       r"github (issues?|alerts?|inbox)|dependabot|code[- ]scanning|secret[- ]scanning|"
                       r"repo inbox|triage (the )?issues)\b", re.I)
RE_AUTONOMY = re.compile(r"\b(unattended|overnight|walk away|autonomous|while i'?m (away|out)|no questions)\b", re.I)
RE_VAGUE = re.compile(r"^\s*(make it better|improve (this|it)|clean (this|it) up|somehow|maybe)\b|"
                      r"\b(not sure|something like|vague|idea)\b", re.I)
RE_MULTI = re.compile(r"\b(then|also|after that|plus|and then)\b", re.I)
RE_SMALL = re.compile(r"\b(typo|rename|bump|one[- ]line|small|quick|single file)\b", re.I)
RE_LARGE = re.compile(r"\b(whole|entire|end[- ]to[- ]end|from scratch|architecture|system|refactor)\b", re.I)
# A story can contain a login, a secret, a crash and a release. Those words do
# not turn it into a software change. Mixed implementation requests still use
# the engineering route; uncertain requests remain the agent's decision.
RE_CREATIVE = re.compile(r"\b(story|stories|poem|novel|chapter|dialogue|lore|lyrics|"
                         r"worldbuilding|magic system|character backstory)\b", re.I)
RE_IMPLEMENTATION = re.compile(r"\b(implement|debug|code|repository|codebase|"
                               r"endpoint|api|compiler|unit test)\b", re.I)

# The skill that owns a named game, engine, app or tool. Skill descriptions are in
# every model's context, yet a prompt that names the game loaded its owner skill in
# 1 of 57 measured cases, so the prompt hook says the name. The separators are
# optional: the same table reads folder names (Marvel-Rivals, GTA6_saves).
_S = r"[ _-]?"
DOMAIN_SKILLS = [(re.compile(pattern, re.I), skill) for pattern, skill in (
    (r"(?<![a-z])(?:fivem|cfx(?:\.re)?|qb-?core|qbox|ox_(?:lib|inventory|target)|fxmanifest|txadmin)(?![a-z])", "fivem-forge"),
    (rf"(?<![a-z])(?:gta|grand theft auto){_S}(?:vi|6)(?![a-z0-9])", "gta6-save-forge"),
    (rf"(?<![a-z])(?:(?:gta|grand theft auto){_S}(?:v|5)|script{_S}hook{_S}v\w*|shvdn)(?![a-z0-9])", "gta-forge"),
    (rf"(?<![a-z])rim{_S}world", "rimworld-forge"),
    (r"(?<![a-z])(?:roblox|luau\b)", "roblox-game-development"),
    (r"(?<![a-z])skyrim", "skyrim-tool-router"),
    (rf"(?<![a-z])fallout{_S}4(?![0-9])", "fallout4-forge"),
    (rf"(?<![a-z])cyberpunk{_S}(?:2077|mods?|modding|redmod|forge)(?![a-z])", "cyberpunk-forge"),
    (rf"(?<![a-z])marvel{_S}rivals", "marvelrivals-forge"),
    (rf"(?<![a-z])monster{_S}hunter", "monsterhunter-forge"),
    (rf"(?<![a-z])(?:risk{_S}of{_S}rain|ror{_S}2)(?![a-z])", "ror2-forge"),
    (rf"(?<![a-z])darkest{_S}dungeon", "darkestdungeon-forge"),
    (r"(?<![a-z])(?:minecraft|neoforge|fabric mod)", "minecraft-forge"),
    (rf"(?<![a-z])(?:koikatsu|honey{_S}select)(?![a-z])", "illusion-forge"),
    (rf"(?<![a-z])wallpaper{_S}(?:engine|forge)(?![a-z])", "wallpaper-forge"),
    (r"(?<![a-z])(?:undervolt\w*|overclock\w*|vbios)(?![a-z])", "gpu-forge"),
    (r"\b(?:image|picture|photo)\b.{0,40}\b(?:to|into)\b.{0,20}\b(?:3d|three\.?js|glb)\b", "img2threejs"),
    (r"\b(?:build|write|make|create)\b.{0,30}\bmcp server\b", "build-mcp-server"),
    (r"\bmcp\b.{0,60}\b(?:not? (?:connect|load|start)\w*|fail\w*|disconnect\w*|broken|timed? ?out)", "mcp-server-diagnostics"),
    (rf"(?<![a-z])(?:lm{_S}studio|local model|gguf)(?![a-z])", "local-model-ops"),
    (r"\bobsidian\b.{0,60}\b(?:note|vault|canvas|base|callout|wikilink)", "obsidian-markdown"),
)]
# A game, engine or mod without an owner of its own goes to the general skill for it.
RECIPE_OWNERS = {"game-web": "game-dev-starter", "game-unity": "game-dev-starter", "game-unreal": "game-dev-starter",
                 "game-godot": "game-dev-starter", "game-roblox": "roblox-game-development",
                 "modding": "game-modding", "mod-unity": "game-modding", "mod-unreal": "game-modding",
                 "mod-godot": "game-modding", "mod-skyrim": "skyrim-tool-router"}


def domain_skills(text):
    """Owner skills named by a request or a folder path, in table order."""
    found = [skill for pattern, skill in DOMAIN_SKILLS if pattern.search(text)]
    # FiveM is a GTA V server platform: "GTA V FiveM job" belongs to the FiveM owner.
    if "fivem-forge" in found:
        found = [skill for skill in found if skill != "gta-forge"]
    return list(dict.fromkeys(found))


def owner_skills(text, root=None, recipes=None):
    """At most two skills that own the job, or [] (creative writing owns no tool)."""
    text = request_text(text or "")
    if creative_request(text):
        return []
    named = domain_skills(text)
    if not named:
        ids = list(_recipe_ids(text, signals(text), root)) if recipes is None else recipes
        named = [RECIPE_OWNERS[r] for r in ids if r in RECIPE_OWNERS]
    return list(dict.fromkeys(named))[:2]


# Detail is the counterweight to a vague word: a request that names files, commands,
# acceptance criteria or a number is actionable even if it says "idea" somewhere.
RE_CONCRETE = re.compile(r"`[^`]+`|\b[\w./-]+\.(py|js|ts|tsx|jsx|ps1|md|json|ya?ml|cs|cpp|rs|go|lua|txt)\b"
                         r"|\b(line \d+|function \w+|class \w+|endpoint|command)\b", re.I)
RE_ACCEPT = re.compile(r"\b(must|should|acceptance|so that|tests?|verify|expected|reproduce|steps?)\b", re.I)


def detail_score(text):
    """0 = a wish, 3+ = a work order. Used to decide whether asking is material."""
    score = 0
    if len(text.split()) >= 25:
        score += 1
    if RE_CONCRETE.search(text):
        score += 1
    if RE_ACCEPT.search(text):
        score += 1
    if re.search(r"\d", text):
        score += 1
    return score


def _godot(text):
    """(Godot is meant, the game is already packed, a file only a project has is named)."""
    named = bool(re.search(r"\bgodot\b", text, re.I))
    pck = bool(RE_PCK.search(text)) and (named or not RE_SOUND.search(text))
    packed = bool(RE_GODOT_PACKED.search(text)) or (pck and not RE_PACKING.search(text) and not (named and RE_OWN.search(text)))
    project = bool(RE_GODOT_PROJECT.search(text))
    return packed or pck or project or named, packed, project


def _packed_godot_game(root):
    """A pack file in this folder that starts with Godot's own four bytes."""
    try:
        for path in sorted(Path(root).glob("*.pck"))[:20]:
            with open(path, "rb") as handle:
                if handle.read(4) == b"GDPC":
                    return True
    except OSError:
        pass
    return False


def signals(text):
    software_design = bool(RE_SOFTWARE_DESIGN.search(text))
    return {
        "bug": bool(RE_BUG.search(text)),
        "feature": bool(RE_FEATURE.search(text)),
        "research": bool(RE_RESEARCH.search(text)),
        "docs": bool(RE_DOCS.search(text)),
        "release": bool(RE_RELEASE.search(text)),
        "design": bool(RE_DESIGN.search(text)) and (not software_design or bool(RE_UI.search(text))),
        "game": bool(RE_GAME.search(text)) or any(_godot(text)) or bool(RE_UPROJECT.search(text)),
        "security": bool(RE_SECURITY.search(text)),
        "token_cost": bool(RE_TOKEN_COST.search(text)),
        "software_design": software_design,
        "performance": bool(RE_PERFORMANCE.search(text)),
        "telemetry": bool(RE_TELEMETRY.search(text)),
        "context": bool(RE_CONTEXT.search(text)),
        "diagram": bool(RE_DIAGRAM.search(text)),
        "recent": bool(RE_RECENT.search(text)),
        "github": bool(RE_GITHUB.search(text)),
        "autonomy": bool(RE_AUTONOMY.search(text)),
        "vague": bool(RE_VAGUE.search(text)),
        "multi": bool(RE_MULTI.search(text)),
        "small": bool(RE_SMALL.search(text)),
        "large": bool(RE_LARGE.search(text)),
        "detail": detail_score(text),
    }


def _artifact_ids(text):
    return [name for name, pattern in ARTIFACTS.items() if pattern.search(text)]


def creative_request(text):
    # Backticks signal detail, but a quoted title or output filename is not
    # implementation evidence. Keep actual source paths and engineering terms.
    return bool(RE_CREATIVE.search(text)) and not (
        RE_IMPLEMENTATION.search(text) or RE_CONCRETE.search(text.replace("`", "")))


def _creative_outputs(text):
    """An explicit file delivery survives creative routing. Ignore plot references."""
    # Keep the match local to a delivery phrase. "A poem about a lost PDF"
    # is a writing task even when the story contains technical vocabulary.
    cues = re.finditer(r"\b(?:deliver|export|save|attach|format|render|convert|output|"
                       r"as|into|provide|make|create|give me|"
                       r"in (?=(?:pdf|docx|pptx|mp4|xlsx|csv)\b))\b", text, re.I)
    outputs = []
    for cue in cues:
        clause = re.split(r"[;!?\n]|\b(?:about|where|whose|who)\b", text[cue.end():cue.end() + 96],
                          maxsplit=1, flags=re.I)[0]
        outputs.extend(_artifact_ids(clause))
    return list(dict.fromkeys(outputs))


def _recipe_ids(text, s, root):
    """Propose checks only. Never infer editor access from an installed game's name."""
    if s["bug"]:
        yield "debug"
    if RE_BINARY.search(text):
        yield "reverse-engineering"
    yield from _artifact_ids(text)
    if RE_ASSET.search(text):
        yield "assets-3d"
    if s["game"] or RE_MOD.search(text):
        godot, packed, godot_file = _godot(text)
        named = {"unity": re.search(r"\bunity\b", text, re.I), "roblox": re.search(r"\broblox\b", text, re.I),
                 "unreal": RE_UNREAL.search(text) or RE_UPROJECT.search(text), "godot": godot}
        engines = [e for e in ("unity", "unreal", "godot", "roblox") if named[e]]
        skyrim = re.search(r"\bskyrim\b", text, re.I)
        modding = RE_MOD.search(text) and (RE_A_MOD.search(text) or not RE_MOD_SUPPORT.search(text))
        apart = engines in (["unity"], ["unreal"]) and RE_TAKE_APART.search(text) and not RE_OWN.search(text)
        if modding or skyrim or apart or (packed and engines == ["godot"]):
            if re.search(r"\bload order\b", text, re.I):
                yield "load-order"
            if skyrim:
                yield "mod-skyrim"
            elif len(engines) == 1 and engines[0] in ("unity", "unreal", "godot"):
                yield "mod-" + engines[0]
            elif not engines and root and _packed_godot_game(root):
                yield "mod-godot"
            else:
                yield "modding"
        elif len(engines) == 1 and (godot_file or RE_UPROJECT.search(text) or RE_MAKE_IN.search(text) or re.search(
                r"\b(game|project|editor|studio|scene)s?\b", text, re.I)):
            yield "game-" + engines[0]
        elif not engines and root:
            # Only these explicit project markers in the folder itself, never a recursive search.
            matches = [name for name, marker in (("unity", "ProjectSettings/ProjectVersion.txt"),
                                                  ("godot", "project.godot")) if (Path(root) / marker).is_file()]
            matches += ["unreal"] if any(Path(root).glob("*.uproject")) else []
            if len(matches) == 1:
                yield "game-" + matches[0]
    if s["research"] or s["recent"]:
        yield "research"


def request_text(text):
    """Recognize a leading attachment envelope, never strip an ordinary quoted heading."""
    if text.lstrip().startswith("# Files mentioned by the user:"):
        marker = re.search(r"(?m)^# My request:[ \t]*\r?$", text)
        if marker:
            return text[marker.end():].lstrip()
    return text


def route(text, provider=None, home=None, root=None):
    """Advisory signals, never authority to ask, publish, delegate or cut scope."""
    text = request_text(text or "")
    s = signals(text)
    specialists = []

    # Asking is only justified when the request is vague AND thin. "I have an idea for
    # X, it must do Y, here is the file" is a work order with the word "idea" in it.
    ambiguous = s["vague"] and s["detail"] <= 1
    # A spec, an interface design or a diagram as the deliverable is writing, not a code change.
    design_only = (s["software_design"] or s["diagram"]) and not RE_BUILD.search(text)

    creative = creative_request(text)
    if creative:
        primary, why = "lightweight", "creative deliverable; preserve the requested scope and voice"
        checkpoints = "none"
    elif ambiguous:
        primary, why = "requirements-pass", "the request does not yet name a concrete outcome"
        specialists += ["brainstorming", "software-design"]
        checkpoints = "ask once, then proceed"
    elif s["release"] and (s["security"] or s["large"] or s["multi"]):
        primary, why = "lifecycle", "change reaches release, security or several phases"
        specialists += ["release-checklist", "ci-convergence", "repo-inbox"]
        checkpoints = "phase gates"
    elif s["autonomy"] and (s["feature"] or s["large"] or s["multi"] or s["detail"] >= 2):
        primary, why = "superpowers-autonomous", "long, authorised run with a clear goal"
        specialists += ["writing-plans", "executing-plans", "one-shot-completion"]
        checkpoints = "none until blocked"
    elif s["bug"] and s["small"] and not s["security"]:
        primary, why = "lightweight", "one concrete failure with a known target"
        specialists += ["systematic-debugging"]
        checkpoints = "none"
    elif s["bug"] and not s["large"] and not s["multi"]:
        primary, why = "lightweight", "one concrete failure with a known target"
        specialists += ["systematic-debugging"]
        checkpoints = "none"
    elif s["research"] or s["recent"]:
        primary, why = "lightweight", "an answer is the deliverable, not code"
        specialists += ["research-verification", "grounded-citations"]
        checkpoints = "none"
    elif design_only:
        primary, why = "lightweight", "a spec, design or diagram is the deliverable, not code"
        checkpoints = "none"
    elif s["docs"] and not s["feature"]:
        primary, why = "lightweight", "files only, no behaviour change"
        specialists += ["public-copy-durability"] if s["release"] else []
        checkpoints = "none"
    elif s["feature"] and (s["large"] or s["multi"]):
        primary = "superpowers-autonomous" if s["autonomy"] else "lifecycle"
        why = ("long, authorised run with a clear goal" if primary == "superpowers-autonomous"
               else "several phases or a large surface")
        specialists += ["writing-plans", "executing-plans", "requesting-code-review"]
        checkpoints = "plan review only"
    elif s["design"] and not s["feature"]:
        primary, why = "lightweight", "visual change with a concrete target"
        specialists += ["impeccable", "visual-verification"]
        checkpoints = "none"
    elif s["feature"]:
        primary, why = "lightweight", "single, well-scoped addition"
        specialists += ["test-driven-development", "check-work"]
        checkpoints = "none"
    else:
        primary, why = "lightweight", "no signal that any heavier workflow would pay for itself"
        checkpoints = "none"

    if s["security"] and not creative:
        # Security review and hardening live in reliability-engineering
        # (references/security-hardening.md).
        specialists.append("reliability-engineering")
        if primary == "lightweight" and not design_only:
            primary, why = "lifecycle", "touches authentication, money, personal data or a trust boundary"
            checkpoints = "phase gates"
        elif primary == "requirements-pass":
            checkpoints = "ask once, then phase gates"
    recipes = _creative_outputs(text) if creative else list(_recipe_ids(text, s, root))
    asset_hub = None
    if any(k in ("assets-3d", "modding", "mod-skyrim", "mod-unity", "mod-unreal", "mod-godot") for k in recipes):
        asset_hub = ("Shared assets: pin originals from a read-only hub with TOOLS/asset_hub.py "
                     "(ASSETS.lock.json), verify before use, stage an independent copy only for editing or delivery")
    # Keep the primary workflow, but don't lose the actual work in a multi-phase prompt.
    if "debug" in recipes and "systematic-debugging" not in specialists:
        specialists.insert(0, "systematic-debugging")
    if "reverse-engineering" in recipes:
        specialists.append("reverse-engineering")
    owners = owner_skills(text, root, recipes)
    if owners:
        specialists[:0] = owners
    elif (s["game"] and not creative) or any(k not in ("debug", "research", "reverse-engineering") for k in recipes):
        specialists.append("capability-routing")
    if s["token_cost"] and not creative:
        specialists.append("token-efficiency")
    if s["github"] and not creative and "repo-inbox" not in specialists:
        specialists.append("repo-inbox")
    if s["design"] and not creative and "impeccable" not in specialists:
        specialists.append("impeccable")
    if not creative:
        # Canonical owners of the adapted Pocock/Addy guides and the original diagram
        # and recency guides; each skill's router table names the reference to read.
        for signal, owner in (("software_design", "software-design"),
                              ("performance", "reliability-engineering"),
                              ("telemetry", "reliability-engineering"),
                              ("context", "token-efficiency"),
                              ("diagram", "diagram-design"),
                              ("recent", "research-verification")):
            if s[signal]:
                specialists.append(owner)
    specialists = list(dict.fromkeys(specialists))

    # One primary workflow only: a mixed task still runs one pipeline and borrows
    # specialists, rather than chaining two methodologies.
    return {"advisory": True, "primary": primary, "specialists": specialists, "checkpoints": checkpoints,
            "reason": why, "signals": {k: v for k, v in s.items() if v},
            "recipes": recipes, "asset_hub": asset_hub,
            "resolved": resolve(specialists, available_skills(provider, home, specialists)) if specialists else [],
            "continuity": "TOOLS/task_state.py next|resume keeps progress across sessions"}


# When a specialist is not installed (a plugin skill, or a name folded into a router),
# the task still has to run: each such intent names an installed fallback.
FALLBACKS = {
    "impeccable": ["popular-web-designs"],
    "visual-verification": ["dogfood"],
    "one-shot-completion": ["coding-discipline", "executing-plans"],
    "check-work": ["verification-discipline"],
    "ci-convergence": ["release-checklist"],
    "capability-routing": ["capability-profiles"],
    "public-copy-durability": ["release-checklist"],
    "repo-inbox": ["github-fleet-maintenance"],
}

BUNDLE_SKILLS = Path(__file__).resolve().parents[1] / "_CANONICAL-SKILLS"


def provider_dirs(home=None):
    """Each provider's user skills folder."""
    home = Path(home or Path.home())
    local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (home / ".claude"))
    return {
        "claude": claude / "skills",
        "codex": home / ".agents" / "skills",
        "grok": home / ".grok" / "skills",
        "kimi": home / ".kimi-code" / "skills",
        "hermes": local / "hermes" / "skills",
        "antigravity": home / ".gemini" / "config" / "skills",
    }


def _skills_roots(provider, home):
    """Every folder this provider reads user skills from, its own first."""
    roots = [_skills_root(provider, home)]
    base = Path(home or Path.home())
    if provider in ("grok", "kimi", "antigravity"):
        roots.append(base / ".agents" / "skills")
    elif provider == "codex":
        roots.append(base / ".codex" / "skills")
    return roots


def _skills_root(provider, home):
    if not provider:
        return BUNDLE_SKILLS
    # Hermes exports the current named profile as HERMES_HOME; a named profile
    # keeps its own skills folder and must not borrow the base profile's.
    if provider == "hermes" and os.environ.get("HERMES_HOME"):
        return Path(os.environ["HERMES_HOME"]) / "skills"
    return provider_dirs(home)[provider]


def _candidates(want):
    return [want] + FALLBACKS.get(want, [])


def available_skills(provider=None, home=None, wants=None):
    """What this provider can actually see: a dict of name -> origin.

    A skill sitting in the bundle's source tree is not installed anywhere. Only when no
    provider is given (CLI use inside the repo) do we report source skills, and they are
    labelled `source` so nothing claims they are discoverable.
    """
    found = {}
    names = None if wants is None else {c for want in wants for c in _candidates(want)}
    try:
        root = _skills_root(provider, home)
        for folder in _skills_roots(provider, home):
            if folder.is_dir():
                paths = folder.iterdir() if names is None else (folder / name for name in names)
                found.update({p.name: "provider" if provider else "source" for p in paths if (p / "SKILL.md").is_file()})
        if provider == "claude" and (wants is None or any(w not in found for w in wants)):
            found.update(claude_plugin_skills(root.parent, names))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass  # an unreadable folder or plugin registry must not break routing
    return found


def claude_plugin_skills(claude_root, names=None):
    """Skills Claude loads from its native plugins, under their `plugin:skill` names.

    Claude gets Ponytail as a native plugin, and Superpowers when asked for; the bundle
    then removes the copies from ~/.claude/skills, so the folder alone said they were missing.
    Only user-scope plugins are counted (a project-scope one loads in its project
    only), and a plugin switched off in settings.json offers nothing.
    """
    found = {}
    claude_root = Path(claude_root)
    registry = claude_root / "plugins" / "installed_plugins.json"
    if not registry.is_file():
        return found
    data = json.loads(registry.read_text(encoding="utf-8-sig"))
    enabled = {}
    settings = claude_root / "settings.json"
    if settings.is_file():
        try:
            enabled = json.loads(settings.read_text(encoding="utf-8-sig")).get("enabledPlugins") or {}
        except ValueError:
            enabled = {}
    for key, entries in (data.get("plugins") or {}).items():
        if enabled.get(key) is False:
            continue
        name = key.split("@", 1)[0]
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name):
            continue
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict) or entry.get("scope", "user") != "user":
                continue
            skills = Path(str(entry.get("installPath") or "")) / "skills"
            if entry.get("installPath") and skills.is_dir():
                paths = skills.iterdir() if names is None else (skills / n for n in names)
                found.update({"%s:%s" % (name, p.name): "plugin"
                              for p in paths if (p / "SKILL.md").is_file()})
    return found


def _in_pool(candidate, pool):
    """The pool key for a candidate: its plain name first, else a `plugin:` copy."""
    if candidate in pool:
        return candidate
    return next((key for key in sorted(pool) if key.endswith(":" + candidate)), None)


def resolve(specialists, available=None):
    """Map each specialist intent to a skill that exists in the place we looked."""
    pool = available if isinstance(available, dict) else {n: "source" for n in (available or ())}
    resolved = []
    for want in specialists:
        for candidate in _candidates(want):
            key = _in_pool(candidate, pool)
            if key:
                origin = pool[key]
                if candidate == want:
                    via = "bundle" if origin == "source" else "installed"
                elif origin == "source":
                    via = "bundle"
                else:
                    via = "fallback"
                resolved.append({"want": want, "use": key, "via": via, "origin": origin})
                break
        else:
            resolved.append({"want": want, "use": None, "via": "unavailable", "origin": None})
    return resolved


def brief(result, provider=None, home=None):
    """One workflow and at most three checks from the provider's own recipe file."""
    ids = result["recipes"]
    catalog = {}
    if ids:
        try:
            path = _skills_root(provider, home) / "capability-profiles" / "references" / "task-recipes.json"
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if data.get("schema") == 1:
                for row in data["tasks"]:
                    checks = row.get("checks")
                    if isinstance(checks, list) and checks and isinstance(checks[0], str) and 0 < len(checks[0]) <= 240:
                        catalog[row["id"]] = checks[0]
        except (OSError, ImportError, ValueError, KeyError, AttributeError, TypeError):
            catalog.clear()
    skills = list(dict.fromkeys(item["use"] for item in result["resolved"] if item["use"]))
    return {"schema": 1, "advisory": True, "primary": result["primary"],
            "source": provider or "bundle", "skills": skills[:3],
            "unresolved": [item["want"] for item in result["resolved"] if not item["use"]],
            "checks": {key: catalog.get(key) for key in ids[:3]},
            "omitted": {"skills": max(len(skills) - 3, 0), "recipes": ids[3:]}}


def main(argv=None):
    ap = argparse.ArgumentParser(description="One workflow for a task, chosen deterministically")
    ap.add_argument("text", nargs="*", help="what the user asked for")
    ap.add_argument("--stdin", action="store_true", help="read the request from UTF-8 stdin instead of argv")
    output = ap.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true")
    output.add_argument("--brief", action="store_true", help="compact advisory JSON with verification checks")
    ap.add_argument("--provider", type=str.lower, choices=("claude", "codex", "grok", "kimi", "hermes", "antigravity"))
    ap.add_argument("--root", type=Path, help="optional project root for engine markers")
    ap.add_argument("--home")
    args = ap.parse_args(argv)
    if bool(args.text) == args.stdin:
        ap.error("supply either text or --stdin")
    text = sys.stdin.buffer.read().decode("utf-8-sig", "replace") if args.stdin else " ".join(args.text)
    result = route(text, args.provider, args.home, args.root)
    if args.brief:
        print(json.dumps(brief(result, args.provider, args.home), separators=(",", ":")))
    elif args.json:
        print(json.dumps(result, indent=1))
    else:
        print("primary: %s (%s)" % (result["primary"], result["reason"]))
        print("specialists: %s" % (", ".join(result["specialists"]) or "-"))
        if result["recipes"]:
            print("suggested checks: %s" % ", ".join(result["recipes"]))
        for item in result["resolved"]:
            if item["use"]:
                print("  %-32s -> %s (%s)" % (item["want"], item["use"], item["via"]))
        print("checkpoints: %s" % result["checkpoints"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
