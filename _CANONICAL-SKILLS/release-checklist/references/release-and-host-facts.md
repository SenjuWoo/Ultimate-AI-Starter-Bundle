# Release and agent-host facts

Facts from the 2026-12-15 forge fleet release pass (RimWorld, GTA6, PBP, OBS,
GPU, Minecraft and Roblox build and release reports). Each one cost a red run or
a broken artifact once. Read when a release, a CI change or an agent-host quirk
is in play.

## CI and release

- **A matrix renames the required check.** Turning a required job `test` into a
  matrix reports `test (windows-latest, 3.12)`, and the branch rule still waits
  for `test` forever. Keep one aggregate job named for the required check that
  `needs:` the matrix legs (Backroom-Forge's ruleset required `checks` while CI
  reported `checks (3.10)` / `checks (3.14)`).
- **The quality record comes before the tag.** The release hook blocks a tag
  until `QUALITY.md` assesses the new version, so the QUALITY commit is the
  release SHA: commit it, push, get that SHA green, then tag it.
- **Ship what the installer runs.** When an installer runs tests (or any shipped
  script) by default, the archive must carry those files. A release test parses
  the shipped docs and installer for the file names they reference and asserts
  each one is in the archive.
- **Version bumps touch declared version files only.** A repo-wide string replace
  renamed a Minecraft `1.15.1` data key along with the version. Bump through the
  project's version list (the files CI checks), never a tree-wide replace.
- **A Rust release build carries the builder's home folder.** Panic messages embed source paths: one public ZIP
  held the Windows account name 238 times. Search the bytes for the home folder, `CARGO_HOME` and the project
  path before publishing (before any packer compresses them), and build with
  `--config target.<triple>.rustflags=['--remap-path-prefix=<from>=<to>', ...]`, which adds to the project's
  flags where `RUSTFLAGS` would replace them.
- **A pull request scan reports changed lines only.** Read `code-scanning/alerts?ref=refs/pull/<n>/head` before a
  merge, then wait for every language's analysis of the exact main commit
  (`code-scanning/analyses?ref=refs/heads/main`) before a tag: CodeQL's default setup can add a language by itself
  and open alerts on code nobody touched.
- **A missing token scope is unknown, not zero.** Secret scanning needs a scope a
  default `gh` login may lack; report `unknown: scope` with the fix
  (`gh auth refresh -s <scope>`), never `0`.

## Agent hosts

- **Packaged Claude host redirects AppData writes.** Under the packaged (MSIX)
  Claude app, writes to `%LOCALAPPDATA%\<app>` land in the package cache, so an
  agent there cannot fix an unpackaged app's per-user settings; say so and give
  the user the command for a normal terminal (`uabs msix_redirect.py` reports it).
- **Run a batch file by path.** `cmd /c X.bat` by bare name fails when
  `NoDefaultCurrentDirectoryInExePath` is set; use `.\X.bat` or the full path.
- **Windows `os.replace` races under parallel tests.** Another process holding the
  target briefly gives `PermissionError`; retry a few times with a short sleep.
- **Skill roots are scanned recursively.** Hermes and Codex load every `SKILL.md`
  below a skill root, so a sub-guide inside a router skill must not be named
  `SKILL.md` (use `references/<topic>.md`).
