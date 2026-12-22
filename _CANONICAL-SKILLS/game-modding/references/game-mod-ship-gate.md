# Final release gate

```text
VERSION SNAPSHOT: PASS|FAIL
WORKSPACE LAYOUT: PASS|FAIL|N/A
SOURCE INVENTORY: PASS|FAIL
BUILD: PASS|FAIL|N/A
FRAMEWORK VALIDATION: PASS|FAIL|N/A
ASSET VALIDATION: PASS|FAIL|N/A
DEPENDENCY GRAPH: PASS|FAIL
PACKAGE ROOTS: PASS|FAIL
UPGRADE/UNINSTALL: PASS|FAIL
SAVE/MULTIPLAYER: PASS|FAIL|UNTESTED
RUNTIME STATUS: user-confirmed-runtime | runtime-evidenced | tool-validated | assistant-claimed | contradicted
PRESENTATION: PASS|FAIL|N/A
ENCYCLOPEDIA SYNC: PASS|PENDING|N/A
UNRESOLVED: none | exact risks
```

Never collapse `UNTESTED` into `PASS`.

`WORKSPACE LAYOUT` is PASS only when one current version source exists, the
current package root agrees with it, old snapshots are archived rather than
scattered, and caches are outside the package. Run
`uabs workspace <root>` and resolve its stale-root warning. `N/A`
only for a project with no package or version state.

`PRESENTATION` is PASS only for a public release and only when
`uabs page <root> --kind <kind>` passes: real cover, at least
three gallery stills, three local README images with alt text, and the
kind-specific shot (face, angles, wide/detail, motion, or menu). `N/A` is for a
private build that is not being published; never mark a text-only public page
PASS.

`ENCYCLOPEDIA SYNC` is PASS only when the version-pinned field note under
`%ENCYCLOPEDIA_ROOT%\games\<game>.md` and the error-registry entry are written.
`PENDING` with the reason is acceptable when the encyclopedia is absent, and
the same content must be carried in the project's `STATE.md`. Never invent a
build hash or a registry entry to make this line PASS.


Ownership, versioning, the evidence ladder and the never-invent laws: `MODDING-LAWS.md` in this folder.
