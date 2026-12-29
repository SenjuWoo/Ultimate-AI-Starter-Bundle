---
name: reliability-engineering
description: "Reliability for state, retries, migrations, processes, trust boundaries, secrets, shells, security hardening, performance tuning, debug logging, and product telemetry."
---

# Reliability engineering

Code that writes state, retries, migrates, spawns processes or touches another trust boundary fails in ways a happy-path test never shows.

## What gets missed most

- **User config is data.** Change only the keys you own, keep unknown ones, keep a copy of the original bytes, then parse the result again. Never replace a live config with a template.
- **An uncertain write is not a failed write.** After a timeout read the real state before repeating it: that is where double releases, PRs, mails and config blocks come from.
- **Wait for the condition, bound to the exact run, commit or job.** `uabs wait` does it for a process or the CI of one commit (exit 0 pass, 1 fail, 8 still pending at the timeout, 2 no check registered within a minute, 3 unknown). A timeout is never success.
- **Report per item.** One green banner while a required provider, file or check is red is a false result; a retry touches only what is still open.
- **A fallback says that it is one** when it changes quality, data freshness, cost or tool access, and it has its own test.
- **Child processes:** keep the PID, stop exactly that tree on every way out, never kill by program name.
- **Order is a decision.** Folder and API listings have no guaranteed order: sort, with a tie-break, before taking the first.
- **Migrations:** the old state stays until the new one is verified, a second run changes nothing, and an interrupted run can be finished.
- **Two repositories that must fit together** state the supported range in a file both read, and test a version just inside and just outside it.
- **Downloads:** resolve `latest` to a fixed version before use, record it with its hash, check archive paths before unpacking.
- **CPU cost of a mostly idle program:** process time ticks too coarsely below about 0.1 %. Alternate the old and new build, read `QueryProcessCycleTime`, hold steady what the program reacts to, and state that condition beside the number.
- **Consent stays narrow.** Do not switch off approvals globally to get rid of one prompt.
- **A file name is data, also for `cmd.exe`.** `subprocess` quotes only arguments with spaces, so a name like `y&mkdir X&.exe` passed to a `.cmd` or `.bat` runs `mkdir`. Quote every argument yourself, with `/v:off`.
- **Parallel writers** (agents, hooks, installers) each get their own temp name; a shared file gets a lock or a detect-and-stop.

## Pages with the details

Pick the row that matches the change and read that reference before writing the code.

| When | Read |
|---|---|
| Writing manifests, databases, JSON/YAML/TOML, caches, indexes, save files, generated reports, or other persisted state | `references/data-integrity.md` |
| Handling API keys, tokens, cookies, credentials, private URLs, environment files, logs, reports, or release artifacts | `references/secret-hygiene.md` |
| Commands cross batch, PowerShell, cmd, Bash, native executable, subprocess, quoting, environment, or exit-code boundaries | `references/shell-boundary-safety.md` |
| Code, installers, archives, configs, subprocesses, or scripts handle filesystem paths across machines | `references/path-portability.md` |
| Adding toggleable debug logs, correlation IDs, process traces, or game-mod logging | `references/observability-first/GUIDE.md` |
| Building features that take user input, authenticate, store personal data, fetch URLs, call an LLM, or add dependencies; threat modeling and security review | `references/security-hardening.md` |
| Something is measurably slow, a performance budget exists, or a regression is suspected: measure, fix one bottleneck, keep or revert | `references/performance-optimization.md` |
| Instrumenting a feature or service that runs in production: structured logs, metrics, traces, alerts, runbooks | `references/observability-instrumentation.md` |
