# Uninstall

`UNINSTALL.bat` (or `powershell -File UNINSTALL.ps1`) removes what the bundle
installed and nothing it cannot prove is its own. Without `-Apply` it is a dry
run: it prints every change and writes a JSON report, and changes nothing else.

| You want to | Run |
|---|---|
| See what would be removed | `UNINSTALL.bat` |
| Remove it | `UNINSTALL.bat -Apply` |
| Also clear the bundle state folder | `UNINSTALL.bat -Apply -RemoveState` |
| Also delete older backups and logs | `UNINSTALL.bat -Apply -RemoveState -Purge` |
| One app only | `UNINSTALL.bat -Apply -Providers Codex` |

## Removed

- Bundle skills whose files still match the install ledger, and opt-in skills
  identical to their source. A skill you edited stays.
- The bundle blocks in `CLAUDE.md`, `AGENTS.md` and Hermes `SOUL.md`
  (preamble, agent team, profile, pack blocks). The files carry no marker
  lines: the instruction ledger,
  `%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\instruction-blocks.json`, records
  each block's exact text and its first and last lines, and the uninstaller
  reads it before `-RemoveState` clears the state folder. Your text around the
  blocks stays byte for byte. A file that only held a starter head an older
  release copied is deleted; one that ends up empty otherwise stays.
- A block you edited past its first and last lines, or a file with bundle text
  but no ledger entry and no markers (the ledger was deleted), is not guessed
  at: it stays and is listed under `left_in_place`. `INSTRUCTION-FILES\` in the
  pack shows the exact text the bundle wires, for removing it by hand.
- Hook entries that run a bundle hook script; MCP entries for context7,
  github, headroom and toolbox that match the bundle's definition; agent files
  stamped `uabs-managed`; the Bundle output style; the skill-listing scope.
- The bash tool-path block, `BASH_ENV`, user PATH folders inside the bundle
  state folder, and user variables whose value equals what the bundle recorded.
- The installer's own `.before-*.bak` / `.bak-*` copies next to those files
  (moved into the uninstall backup, not deleted).

## Kept

The AI apps, Node and Python, compilers and toolchains, companions and forges
(Reverse THIS!, Skyrim Forge, houseCARL, Headroom, RTK, CodeBurn, Playwright
CLI, Universal Modder, the toolbox), native plugins, starter settings, your
profile in `%USERPROFILE%\.uabs\profile`, project folders, linked (junction)
skill folders, same-named entries that differ from the bundle's, and anything
in Hermes' YAML config (Hermes must rewrite that itself). Each one is listed
under `left_in_place` in the report, with a hint.

## Backups and report

Every changed or removed file is copied first to
`%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\backups\uninstall-<date>-<time>\`
(`manifest.json` maps each copy to its original). The report goes to the
`logs` folder next to it, or to `-ReportPath`. Running `-Apply` a second time
changes nothing.

`-NoMachineState` (or `UABS_UNINSTALL_SANDBOX=1`) never reads or writes the
registry; the repository's `TESTS/Test-Uninstall.ps1` uses it with `-EnvStore`
to prove the uninstaller on a fake home.
