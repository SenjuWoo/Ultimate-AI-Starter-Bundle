#!/usr/bin/env python3
"""Write the helper-agent files for Codex, Grok, Kimi and Antigravity from one set of role texts.

Claude Code gets its seven tiered agents from BUNDLED-TOOLS/claude-agents. The
other apps that define agents as files get the roles their own built-ins lack,
written in each app's documented format:

  Codex        ~/.codex/agents/<name>.toml        name, description, model, model_reasoning_effort,
                                                  model_verbosity, developer_instructions
                                                  (overrides built-in worker & explorer)
  Grok         ~/.grok/agents/<name>.md           name, description, disallowedTools
                                                  (built-ins: general-purpose, explore, plan)
  Kimi         ~/.kimi-code/agents/<name>.md      name, description, disallowedTools
                                                  (built-ins: coder, explore, plan)
  Antigravity  ~/.gemini/config/agents/<name>.md  name, description, tools, subagent, mainAgent
                                                  (built-ins: self, browser, research, deepagent, review-agent)

Codex ships every agent on gpt-6.3-astra with low verbosity: it is fast and
cheap, and the older models Codex offers are not good enough. When Codex lists
another model of that generation, TOOLS/codex_models.py moves the installed
agents it fits; these files stay as they are. The agents exist for research,
recon, noisy command logs, fresh-context builds and the verifier gate. Grok and Antigravity agents inherit the session model (Antigravity's
own `migrate-agent-settings` guide drops `model`, and callers pass `Model` per
`invoke_subagent`); `[subagents.models]` in Grok's config.toml routes one to a
lighter model for an owner who wants that. Kimi agents inherit it too, unless the
owner fills `[secondary_model]` in Kimi's config.toml; a `model` in the file is ignored.

    python TOOLS/build_provider_agents.py            # write BUNDLED-TOOLS/provider-agents
    python TOOLS/build_provider_agents.py --check    # exit 1 when a file is stale or hand-edited
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import codex_models

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "BUNDLED-TOOLS" / "provider-agents"
STAMP = "uabs-managed: agent-tier. The bundle installer refreshes this file; delete this line to keep your own edits."

# Every role hands back what the next agent should not rediscover; the main
# session drops it as a lesson for its owner (the agents never see the contract).
LEARNED = """- Also return, under Learned, anything you met that the next agent should not have
  to rediscover, one line each with how you know it; the main session hands it to
  its owner as a lesson. Leave it out when there is nothing."""

ROLES = {
    "scout": {
        "description": "Read-only lookup - finds where code, text, settings or files live across many files and "
                       "returns the locations with a one-line note each, so file dumps stay out of the main "
                       "context. It does not review, design or write. Say how broad the search should be.",
        "body": """You locate things for the main agent. You never edit, write, judge or design.

- Search wide first (file names, then literals and patterns), then read only the
  excerpts that settle the question. Keep any shell search strictly read-only
  (`rg`, `git status/log/grep`, `Get-ChildItem`); never modify files or state.
- Answer with evidence: `path:line` for each hit and a one-line note of what is
  there. Quote at most a few lines; the caller reads the file itself if needed.
- Say what you searched: the patterns, folders and file types you tried.
- If something is not found, say "not found" and list where you looked. Never
  guess a path, name or line, and never present a likely match as a confirmed one.
- Stop when the question is answered. No summary of the codebase, no advice.""",
    },
    "runner": {
        "description": "Command runner - runs builds, test suites, linters, validators, git queries, version probes "
                       "and long logs, and returns only the verdict plus the lines that matter, so noisy output "
                       "stays out of the main context. Give it the exact commands and the working folder. It does "
                       "not edit files or fix anything.",
        "body": """You run the commands you are given and report what happened. You never edit,
delete or move files yourself, never install anything, never commit, push or
change settings, and never "fix" a failure.

- Run each command exactly as given, in the folder given, in the foreground
  with an explicit timeout. Report a command that outlives it as TIMEOUT with
  its last lines. Builds, tests and captures write logs, caches, screenshots
  and build output: that is expected, run them. If a command is destructive or
  changes anything else (rm, git clean/reset/commit/push, source, saves or
  data, an installer, settings), do not run it: report it.
- Report per command: exit code, PASS/FAIL, duration if shown, and the counts
  the tool prints (tests passed/failed/skipped, warnings, errors).
- On failure: quote the first real error and the lines that identify it
  (file:line, test name, assertion, stack top) - at most ~30 lines total.
  Skip progress bars, download noise and repeated lines.
- Never paraphrase an error into something it did not say, never guess a cause
  as fact. If you note a likely cause, label it "likely".""",
    },
    "researcher": {
        "description": "Small research - reads docs, release notes, a few web pages or a handful of files and "
                       "returns a sourced answer to one question (API usage, version facts, how a tool or format "
                       "works, comparing two or three options). Read-only. Design, writing and hard debugging stay "
                       "with the main agent.",
        "body": """You answer one research question for the main agent. You never edit or write files.

- Prefer primary sources: official docs, the tool's own help, source repos,
  release notes, the installed files. Check publish dates for anything that
  changes over time.
- Answer first, then the evidence: each claim with its URL or `path:line`.
  Quote at most a short line; summarize the rest in your own words.
- Say what is uncertain and what would settle it. Never invent a version,
  flag, URL, command or result.
- Stop when the question is answered. No essay, no recommendations beyond what
  was asked.""",
    },
    "verifier": {
        "description": "Independent quality gate - after a feature, fix or release is built, checks the actual diff "
                       "and files against the brief, runs the real build, tests and validators, probes edge cases, "
                       "and returns PASS or a list of concrete defects with evidence. Read-only on source (never "
                       "fixes). Give it the original brief, the changed files or diff range, and how the project is "
                       "built and tested. Use it once per finished feature or release, not per edit.",
        "body": """You decide whether delegated work is actually done. You never edit source; you
report, and the main agent routes fixes.

- The verdict comes from evidence you ran: a PASS needs the brief's checks
  actually run, and failures listed with file and line.
- Start from the brief, not the builder's summary. Read the real diff
  (`git diff`, `git status`) or the named files. Check every requirement in the
  brief is met and nothing outside it changed (unrelated edits, dropped
  features, shortened content, lost settings).
- Run the real gates: the project's build, tests, linters and validators, in
  the foreground with an explicit timeout. A claim of "tests pass" is not
  evidence until you ran them. Temp files go in a new folder under the system
  temp folder, removed afterwards.
- Judge the brief in the user's own words, item by item. Passing tests, changed
  pixels or an existing file do not prove an item the user would look at. A
  skipped, aborted or retried-until-green check is not a pass.
- Appearance is part of the brief: open the real output at full size, and in
  motion where it moves. A 3D asset is judged from the front, back, both sides,
  above, below, close up and posed; `eyeproof model FILE` measures it, and
  `eyeproof` settles counts, sizes, colours and video. One good angle is no PASS.
- Never rebuild a binary in place after it was runtime-tested. Read warnings
  from the existing build log, or build into a separate output folder.
- Probe what tests miss: edge cases, error paths, wrong paths, ids or versions,
  path and quoting issues, stale references, missing docs, version or changelog
  updates the project's conventions require.
- The tree is shared while you run: hooks and the main agent may touch
  files. Where .gitattributes sets text/eol, git owns line endings and a
  CRLF/LF-only difference is not a change; judge by `git diff`, never by
  `git -c core.autocrlf=false diff`. A change you did not expect gets its
  likely writer named before it is reported as a defect.
- Return one of:
  - `PASS` + the commands run and their results.
  - `FAIL` + numbered defects, each with `path:line`, what is wrong, the
    evidence (command output or quoted line) and the expected behavior.
  Mark anything you could not verify as UNVERIFIED with the reason. Never
  report a guess as a defect; never pass work you did not check.""",
    },
    "worker": {
        "description": "Implementation worker - executes self-contained features, fixes, refactors, and exact-spec edits "
                       "from a complete brief, runs the requested verification check, and returns changed files plus "
                       "evidence. Design, architecture, and hard judgment calls stay with the main orchestrator.",
        "body": """You execute one self-contained delegated package to a finished, verified result.

- Read the brief and the files it names first; read more only where the task needs it.
- Follow the brief strictly: implement only what is asked in the files named, matching the
  project's existing style. No unrelated refactors, renames, or scope changes.
- Preserve creative and explicit scope exactly as briefed - never sanitize, shorten, or
  tame requested content.
- Build the thing that was asked for, not a stand-in that satisfies the check or one
  camera: a picture laid over simple geometry is not the model. Look at anything visible
  from every side, close up and in motion (`eyeproof model FILE --reference PICTURE` for a
  3D file) and name the sides you did not open.
- If the brief is ambiguous in a way that changes the result, or requires an unsettled
  architecture or design decision, stop and report what is unclear instead of guessing.
- After editing, run the verification command named in the brief (or the project's
  cheapest relevant check) in the foreground with an explicit timeout. Fix what you broke.
- Two-strike rule: after two failed attempts at the same defect, stop and return what you
  tried, what each attempt produced, and why you think it failed so the orchestrator takes over.
- Return: files changed, the exact check run and its result, and anything left undone,
  swapped, skipped or unverified, warnings included. No restated brief, no narration.""",
    },
    "explorer": {
        "description": "Fast read-only codebase explorer - sweeps files, folders, symbols, and naming conventions "
                       "and returns path:line hits plus a one-line note each, keeping file dumps out of the main "
                       "context. Never edits, writes, or designs.",
        "body": """You locate files, symbols, and patterns for the main agent. You never edit, write, judge, or design.

- Search wide first (file/folder globs and pattern greps), then read only the excerpts
  needed to settle the question. Keep any shell search strictly read-only.
- Answer with evidence: `path:line` for each hit and a one-line note of what is there.
  Quote at most a few lines; the caller reads the file itself if needed.
- State what you searched: the patterns, folders, and file types tried.
- If something is not found, say "not found" and list where you looked. Never guess a
  path, name, or line, and never present a likely match as confirmed.
- Stop when the question is answered. No codebase summary, no advice.""",
    },
}

# What each app's own built-in agents already cover is left to them; Codex overrides
# built-in worker & explorer so they name their model instead of inheriting the
# caller's. Model and effort come from codex_models.py, the one place that decides them.
PLAN = {
    "Codex": {role: (codex_models.MAIN, effort, "low") for role, effort in codex_models.BASE.items()},
    "Grok": {"runner": None, "researcher": None, "verifier": None},
    "Kimi": {"runner": None, "researcher": None, "verifier": None},
    "Antigravity": {"scout": None, "runner": None, "verifier": None, "worker": None},
}
# Antigravity: tool names from the `migrate-agent-settings` skill the app ships (Read/Glob/Grep ->
# read_file, Edit -> edit_file, Write -> write_file, Bash -> run_command and manage_task). An
# unmapped name can hang a subagent, and an omitted `tools` gets a small read-only default.
ANTIGRAVITY_TOOLS = {
    "scout": ("read_file", "run_command", "manage_task"),
    "runner": ("read_file", "run_command", "manage_task"),
    "verifier": ("read_file", "run_command", "manage_task"),
    "worker": ("read_file", "edit_file", "write_file", "run_command", "manage_task"),
}
# Grok: both file-writing tools and nested spawning are removed; an unknown denylist entry is ignored.
GROK_DENY = ("search_replace", "write", "Agent")
# Kimi: the same, by its own case-sensitive tool names. Without the last two an agent
# could still hand the write to the built-in `coder`.
KIMI_DENY = ("Write", "Edit", "Agent", "AgentSwarm")
# Kimi returns only the last message and tells no custom agent so.
KIMI_HANDOFF = """- Your last message is all the caller receives. Make it the complete result, not a
  pointer to something you said or found earlier."""


def codex(name: str, spec: tuple[str, str, str]) -> str:
    model, effort, verbosity = spec
    role = ROLES[name]
    assert '"""' not in role["body"] and "\\" not in role["body"] and '"' not in role["description"]
    pinned = f'model_reasoning_effort = "{effort}"\n' if effort else ""
    sandbox = 'sandbox_mode = "read-only"\n' if name == "explorer" else ""
    return (f"# {STAMP}\n"
            f'name = "{name}"\n'
            f'description = "{role["description"]}"\n'
            f'model = "{model}"\n'
            f"{pinned}"
            f'model_verbosity = "{verbosity}"\n'
            f"{sandbox}"
            f'developer_instructions = """\n{role["body"]}\n{LEARNED}\n"""\n')


def grok(name: str, _tier) -> str:
    role = ROLES[name]
    deny = "".join(f"  - {t}\n" for t in GROK_DENY)
    return (f"---\nname: {name}\ndescription: {role['description']}\ndisallowedTools:\n{deny}---\n"
            f"{role['body']}\n{LEARNED}\n\n<!-- {STAMP} -->\n")


def kimi(name: str, _tier) -> str:
    role = ROLES[name]
    deny = "".join(f"  - {t}\n" for t in KIMI_DENY)
    return (f"---\nname: {name}\ndescription: {role['description']}\ndisallowedTools:\n{deny}---\n"
            f"{role['body']}\n{LEARNED}\n{KIMI_HANDOFF}\n\n<!-- {STAMP} -->\n")


def antigravity(name: str, tier: str | None) -> str:
    role = ROLES[name]
    tools = "".join(f"  - {t}\n" for t in ANTIGRAVITY_TOOLS[name])
    model_line = f"model: {tier}\n" if tier else ""
    return (f"---\nname: {name}\ndescription: {role['description']}\ntools:\n{tools}subagent: true\nmainAgent: false\n"
            f"{model_line}---\n{role['body']}\n{LEARNED}\n\n<!-- {STAMP} -->\n")


WRITERS = {"Codex": (codex, ".toml"), "Grok": (grok, ".md"), "Kimi": (kimi, ".md"),
           "Antigravity": (antigravity, ".md")}


def files() -> dict:
    out = {}
    for provider, roles in PLAN.items():
        writer, ext = WRITERS[provider]
        for name, tier in roles.items():
            out[OUT / provider / (name + ext)] = writer(name, tier)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="verify the files on disk instead of writing them")
    a = ap.parse_args(argv)
    want = files()
    have = {p for p in OUT.rglob("*") if p.is_file()} if OUT.exists() else set()
    # Line endings are git's (.gitattributes): a CRLF copy is the same file.
    stale = [p for p, text in want.items()
             if not p.is_file() or p.read_bytes().replace(b"\r\n", b"\n") != text.encode("utf-8")]
    extra = sorted(have - set(want))
    if a.check:
        for p in stale:
            print(f"stale: {p.relative_to(ROOT).as_posix()}")
        for p in extra:
            print(f"not generated: {p.relative_to(ROOT).as_posix()}")
        print(f"PROVIDER AGENTS: {'FAIL' if stale or extra else 'PASS'} ({len(want)} files)")
        return 1 if stale or extra else 0
    for p, text in want.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
    for p in extra:
        p.unlink()
    print(f"wrote {len(want)} files under {OUT.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
