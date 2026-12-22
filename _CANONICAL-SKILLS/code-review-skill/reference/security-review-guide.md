# Security Review Guide

What review tends to miss even when the usual injection, escaping and hashing
checks pass. Controls for code you are writing are in `reliability-engineering`
(`references/security-hardening.md`).

## Login endpoints under credential-stuffing load

A login endpoint burns expensive password-hash CPU (bcrypt/argon2/PBKDF2 by design) on EVERY attempt, right or wrong. Distributed credential stuffing - tens of thousands of IPs, each staying under per-IP and per-account thresholds - turns that cost into CPU exhaustion for real users, and per-IP rate limiting never triggers. Review any auth endpoint for pre-hash friction, tiered by risk signal, never by single signals alone:

- **Filter before the hash.** Cheap signals first (TLS/JA3 fingerprint, device attestation/trust tokens from prior successful logins, known-bad ASN/reputation lists); obvious automation is rejected or challenged BEFORE password verification runs.
- **Tier the friction.** Trusted device + clean history: verify immediately. Borderline: CAPTCHA/proof-of-work/progressive delay. Obvious bot: drop pre-hash. A fingerprint is a risk signal, not proof - shared NATs, privacy tools and new devices misclassify, so hard-blocking on it alone locks out real users.
- **No hard account lockout as the throttle.** Locking the account hands attackers a victim-targeted denial-of-service; prefer progressive delays and step-up challenges keyed to risk, and screen breached passwords at reset/change.
- **Alert on the auth path itself.** Hash-CPU saturation, attempt velocity per credential (not per IP), and challenge-pass rates are security signals; a login endpoint that is merely slow for everyone is already losing.

## Checks that look done and are not

- **Tokens.** Verification pins the algorithm list, issuer and audience. An
  asymmetric algorithm (RS256, ES256) signs with a private key; code that passes
  it a shared secret does not do what it says. `decode` verifies nothing.
- **Server-side fetches (SSRF).** A string check on the hostname is not enough: a
  public name can resolve to a private address, a redirect can leave the
  allowlist, and the name can resolve differently on the second lookup. Resolve
  once, check the address (IPv6, link-local and cloud metadata `169.254.169.254`
  included), connect to that address, and re-check or refuse every redirect.
- **Object access.** Signed in is not the same as allowed. The owner or tenant
  belongs in the query itself, on writes and list endpoints too. Random IDs stop
  guessing, not access.
- **Paths.** `path.resolve` in Node is text only; it does not follow links. Compare
  real paths, or a symlink or junction inside the root leads out of it. A bare
  `startsWith(root)` also accepts the sibling `root-old`.
- **Commands.** An argument array stops shell injection but not option injection: a
  value that starts with `-` is still read as a flag (`git log --output=<file>`
  writes a file). Put `--end-of-options` or `--` before user values. Quoting a
  value for a shell and then passing it in an array corrupts it. On Windows,
  `.bat` and `.cmd` targets are parsed by `cmd.exe` even without a shell flag.
- **CORS.** Browsers refuse `*` together with credentials, so the real hole is code
  that echoes the request's `Origin` back with credentials allowed.
- **Cookies.** `SameSite=Lax` still sends the cookie on top-level GET navigation, so
  a GET that changes state stays open to CSRF.
- **Uploads and archives.** Check entry paths, links and the total unpacked size,
  not only the name and compressed size.
- **Secrets.** A secret removed in a later commit is still in the history: rotate it.
  Check logs, error bodies and client bundles as well as source.

Rate a finding by what an attacker gets and what they need first. Block the merge
on anything reachable without special access that leaks, changes or runs something.
