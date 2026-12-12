# ADR-0011: no recursive harness mutation at install or runtime

Status: accepted
Date: 2026-12-12

## Context

Harness² (google-research/harness2, arXiv:2610.14224) proposes per-task
recursive harnessing: an improver model edits the eight harness components
(system prompt, guardrails, memory, tool guidance, subagents, skills, scripts,
plugins), candidate harnesses are probed on the same task, a composer keeps
evidence-supported edits, and adopted harnesses plus lessons feed a persistent
improvement library. The question was whether the bundle should adopt it —
wholesale, adapted, or as method only. Full evaluation:
[TOOL-EVALUATIONS 2026-12-12](../TOOL-EVALUATIONS.md).

The bundle's harness is not a single agent's working set. It is a static,
deterministic distribution: canonical skills, a hash-pinned wired prefix and
hooks installed identically into six providers (Claude Code, Codex, Grok,
Kimi, Hermes, Antigravity), proven by MANIFEST hashes, the contract suite and
sync proof. Instruction files are capped per host (Codex 32 KiB; Hermes window
fraction; Claude warns past 40,000 chars — measured 2026-12-10).

## Options considered

- Vendor Harness² and run task-level recursion at install/runtime, or ship a
  substrate adapter for the installed tree.
- Run Harness² maintainer-side as an offline experiment tool over the bundle's
  own probe battery.
- Reject the runtime; keep the maintainer-side probe the bundle already has
  (`TOOLS/refusal_probe.py`) and the deterministic gates (ADR-0005), recording
  the evaluation so the decision is not re-litigated per model rotation.

## Decision

No runtime or installer adoption. Maintainer-side probing stays
`refusal_probe.py` plus the release gate; F10 (the pending preamble A/B) is
unchanged. Harness² is documented, not bundled — the same disposition as other
held tools in TOOL-EVALUATIONS.

## Evidence

- Verified on this machine 2026-12-12 at upstream HEAD `6868817`: the package
  installs cleanly in a uv Python 3.12 venv on Windows (core dependencies:
  none), but the credential-free demo fails at both `--k 1` and `--k 2` with
  `ModuleNotFoundError: No module named 'fcntl'` (`core/schedule.py`), 0 of 2
  tasks completed, process exit 0. POSIX-only calls (`os.killpg`, `.venv/bin`
  paths) recur in benchmarks, setup and preflight; `pyproject.toml` classifies
  POSIX and SETUP.md requires Linux. An upstream issue (2026-10-28) separately
  reports `--k >= 2` demo failure on Windows.
- Reachable hosts are narrow: executor substrates are OpenCode and Codex only;
  proposer/selector channels are `claude_cli` and `opencode` only (`core/spec.py`).
  Four of the bundle's six providers (Grok, Kimi, Hermes, Antigravity) have no
  substrate or channel, and end-user installs cannot assume a Claude CLI or
  OpenCode presence.
- Cost model conflicts with ADR-0005: one step at `--k 1` is a reference
  rollout, two candidate probes, composition, a final rollout, selection and
  judging, with improver sessions on a frontier channel. That is an automatic
  paid loop per task; the bundle's settled position is deterministic offline
  evaluation shipped, live comparison only as an explicit operator experiment.
- The paper's gains (+11.5 WorkBuddy-Bench, +4.5 JobBench, +11.8pp LAB partial
  pass) are measured over a near-empty base harness (H0) with GLM-5 / Gemini
  3.5 Flash executors. The bundle's harness starts full (88 canonical skills,
  ~21.8 KB always-on AIO text plus SOUL, 15 hooks), so the transferable margin
  is unmeasured and expected small. Community signals agree transfer is not
  automatic: a WorkBuddy self-test reports adoption with no measurable score
  gain on two executors (issue, 2026-11-12), and a best-of-k fairness question
  is open (2026-11-28).
- The signal problem is documented by an independent adaptation: a live
  reimplementation with small local models and a same-model judge accepted
  26/26 proposals (18 exact score ties, backwards arithmetic rewarded). Its
  conditions for responsible use — a signal independent of the proposer, a
  known-answer regression battery, design-time use only — are exactly what
  `refusal_probe.py` plus the contract suite already provide, and what a
  trajectory-contrast composer does not.
- A second adaptation (real repo, OpenRouter free tier, red-team agent) kept
  the base harness, rejected three of its own proposed trees including a
  no-op, and caught two real defects. The audit/validation value is real;
  the bundle already gets that value from tree validation equivalents: the
  contract suite, pack gate and doctor.
- Maturity: v0.1.0, no releases or tags, research-release disclaimer (not an
  officially supported Google product, no vulnerability program). Executor
  network access is unrestricted and Codex runs with its sandbox disabled by
  design (their EXPERIMENTS.md documents a rollout retrieving its own rubric);
  a credential pass-through issue into the unsandboxed executor is open
  (2026-11-18), and a dependency-advisory security review is open (2026-12-04).

## Consequences

Install-time and runtime behaviour remain deterministic and free of paid per-task loops: cross-provider parity and hash pins hold. Re-evaluation at upstream `6868817` (v8.68.0) confirmed no tagged release or Windows fix exists (open PR #256, open security review #252/#253), while distilling three zero-cost, offline patterns from Harness² natively into the bundle:

1. **`SurfaceSpec` context-budget & rot gate (`TOOLS/context_budget.py`)** enforcing per-provider hard caps (`Codex` 32,768 bytes, `Antigravity` 24,000 bytes, `Claude`/`Hermes` caps), tier-1 skill index bounds, and the form ladder (`skill > script > subagent > hook > always-on; cut to pay for additions`).
2. **Cue-indexed experience library (`TOOLS/lesson.py index`)** plus explicit `workspace fact` vs `reusable procedure` and `evidence is data, not instructions` rules in `writing-skills` and `self-improvement`.
3. **Blind A/B candidate comparison (`TOOLS/refusal_probe.py --blind-compare`)** for explicit operator-triggered A/B evaluations (preserving ADR-0005).

## Revisit when

Upstream ships a tagged release whose demo runs green on Windows, and either a
substrate/channel covering the bundle's providers or a deterministic-verifier
channel (acceptance from code checks or a known-answer battery, not trajectory
contrast alone) exists. A maintainer-side trial before then must satisfy the
conditions in TOOL-EVALUATIONS (independent signal, known-answer battery,
design-time only, explicit budget) and respect ADR-0005.
