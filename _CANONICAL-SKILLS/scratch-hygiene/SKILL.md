---
name: scratch-hygiene
description: Use when creating temporary files, scripts or folders, or when finishing a task or version whose byproducts are still on disk. Scratch lives in temp and dies at done.
---

# Scratch hygiene

Temporary work is not a delivery. Every scratch item has a lifetime, and a task
is not finished while its byproducts are still on disk.

## Where scratch goes

- Scratch lives under the operating system's temp directory, in one folder per
  task (`%LOCALAPPDATA%\Temp\<task>` on Windows, `$TMPDIR/<task>` elsewhere) -
  never inside the repository, the workspace root, or the user profile root.
- Name the folder after the task so a later sweep can tell whose it is and
  whether anything still needs it.
- Parallel sessions and subagents share `%TEMP%` and the session scratchpad:
  each agent creates one NEW folder of its own (unique suffix, `mkdtemp`) and
  deletes only that. Never write fixed names (`%TEMP%\v.json`) in shared temp,
  and never delete the shared scratchpad.
- A script that turned out reusable is no longer scratch: move it into the
  project's `tools/` or the skill's `scripts/`, delete the temp copy, and say
  where it went.
- Review payloads, extracted archives and copied checkouts belong in the temp
  folder of the task that needed them, not in the project tree.

## Cleanup is part of done

Before reporting a task, version or release finished:

- delete the temp folder created for it - scripts, downloads, extractions,
  generated comparison data;
- delete superseded backups (`.bak`, `.old`, dated copies): keep the newest
  one, not the pile;
- after building a new release, keep the current archive and the previous one
  (the rollback) and delete older ones. Git tags, `STATE.md` and the changelog
  already hold the history and the reasoning; old zips only hold disk space;
- confirm build outputs sit where the workspace expects them
  (`workspace-organization`), not next to the source;
- report what was removed. Deleting anything you did not create needs a
  question first.

## Stop what you started

A finished task leaves no process of its own behind. Before reporting done,
stop every dev server, file watcher, preview, emulator, game or editor
instance, local model server and background command this task started (stop
the exact process you launched - its PID or the tool's own stop command, such
as `backroom_stop` or a preview stop - never a name-wide kill), and say what
was stopped. Processes the user started, and shared services other sessions
use (an MCP server the host owns, a model another chat is using), stay up;
when unsure, ask instead of killing. A background job still running at the
end is either waited on or named in the report with how to stop it.

## Bloat sweep

When a workspace, repository or backup drive grows without explanation, check
the usual suspects before recommending hardware: stale staging folders,
duplicate extracted archives, orphaned caches, superseded backups, and build
directories that restart from zero every time. Every verdict is "keep the
newest (and a backup's original), remove the rest", reported with the count and
the bytes reclaimed.

`python TOOLS/prune_backups.py <project> [...]` reports exactly that for old
release archives, version snapshots, backup files and dated backup folders:
it keeps the newest two releases and, of each backed-up file, the newest backup
and the original; it never touches what Git tracks or anything changed in the
last 15 minutes, and changes files only with `--apply` (old version folders are zipped, not
deleted). The agent's own superseded releases and backups are pruned at each
release; a first cleanup of older or user-made files shows the report and
applies only after the user says yes.

A version bump is the natural moment: the previous version's scratch, staging
and superseded backups are exactly what should not survive into the next
release.
