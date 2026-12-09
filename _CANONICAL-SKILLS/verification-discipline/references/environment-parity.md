# Environment Parity

## Core rule
Compare the actual **environment** before rewriting code around a symptom.

Capture OS/architecture, shell, PATH resolution, runtime/tool versions, locale/encoding, environment variables, working directory, filesystem semantics, permissions, network/proxy, and dependency lock state. Compare local, **CI**, and **production**/user environments using the smallest set of facts that could change behavior.

Reproduce with the target environment or a faithful container/VM/runner when possible. Pin toolchains and make assumptions executable checks.

A dev machine has every external tool and a CI runner has none, so tests that reach a provider check take a different branch there. Before pushing a provider-detecting tool, run the suite once with the provider variables pointed at missing paths and PATH trimmed to python and git. Check usage errors before provider availability, so the exit code does not depend on the machine.

When hiding provider apps for that run, point each provider home variable (for example `HERMES_HOME`) at a fresh throwaway folder under `%TEMP%` and delete it afterwards. A check finds hermes by install path, not PATH, and Hermes builds a full home (about 427 MB of bin, installs and uv cache) in a missing folder on first start.

Do not "fix" a deterministic toolchain mismatch by regenerating artifacts under the wrong version. If parity cannot be achieved, make the environmental contract explicit and test both supported variants.

Hermes config writes: test them on a throwaway profile in the real home (`hermes profile create NAME --no-alias --no-credentials --no-skills`, then `HERMES_HOME=<profile dir> hermes config set ...`, `hermes profile delete` after), not on a fresh temp `HERMES_HOME`: a fresh home bootstraps the isolated runtime and `config set` times out (measured 180 s, file unchanged) where the profile route takes about 12 s.

Listing gitignored files: `git status --porcelain=v1 -z --ignored=matching --untracked-files=all` (parse `!! ` entries), not `git ls-files --others --ignored --directory`, which misses ignored files inside untracked folders (reproduced on git 2.56.1).
