"""Skill health gate: encoding, discoverability, and context budget.

Run against any skills directory (a provider home or the canonical tree). Exits
non-zero on a FAIL so it can gate a build or a CI step.

FAIL conditions (these break the agent, silently):
  * SKILL.md that a strict frontmatter reader cannot open (BOM is the usual cause)
  * frontmatter that is not valid YAML (Codex skips the skill at session start)
  * SKILL.md with no description -- the agent has nothing to match on
  * mojibake in a description
  * canonical tree only: markdown naming a retired skill (BUNDLED-TOOLS/RETIRED-SKILLS.json)
    in backticks as if it were still a skill
  * canonical tree only: markdown naming a script by its bare file name when `uabs`
    has a command for it (readers have `uabs lesson` on PATH, not lesson.py)

WARN conditions (these cost context, not correctness):
  * SKILL.md body over the Agent Skills tier-2 budget (~5k tokens / 500 lines)
  * a description large enough to make the discovery index unnecessarily heavy

Size model (rough character counts, not provider usage or billing):
  tier 1  name + description, candidate discovery index; host loading varies
  tier 2  the SKILL.md body, loaded on activation
  tier 3  reference files, loaded only on demand

    python audit_skills.py <skills-dir> [more dirs...]
"""
import os
import re
import sys

BODY_TOKENS = 5000
BODY_LINES = 500
DESC_TOKENS = 150          # generous; Anthropic's own median is ~80
MOJIBAKE = ('â€', 'Ã©', 'Ã¨', 'Ã¼')


def tokens(s):
    return len(s) / 4.0      # ~4 chars/token, adequate for budgeting


def yaml_error(fm):
    """Return why a strict YAML loader (Codex's) rejects this frontmatter, or ''.

    PyYAML when present; otherwise the rule Codex tripped on: a top-level plain
    scalar (and its folded continuation lines) cannot contain ': ' or ' #'.
    """
    try:
        import yaml
    except ImportError:
        yaml = None
    if yaml is not None:
        try:
            doc = yaml.safe_load(fm)
        except yaml.YAMLError as e:
            return str(e).split('\n')[0]
        if not isinstance(doc, dict):
            return 'frontmatter is not a mapping'
        return '' if isinstance(doc.get('description'), str) else 'description is not a string'
    key, plain = None, []
    for line in fm.split('\n') + ['end:']:
        m = re.match(r'^([A-Za-z_][\w-]*):(?:\s+(.*))?$', line)
        if m:
            text = ' '.join(plain)
            if key and (': ' in text or ' #' in text or text.endswith(':')):
                return "plain scalar '%s' contains ': ' or ' #' -- quote it" % key
            v = (m.group(2) or '').strip()
            key = m.group(1) if v and v[0] not in '"\'|>[{&*!' else None
            plain = [v]
        elif key and line.strip():
            plain.append(line.strip())
    return ''


# Retired names that are still legitimate backticked words: skills owned by an
# external forge or installed elsewhere, CLI/subcommand names, naming examples.
RETIRED_REF_EXEMPT = {'img2threejs', 'roblox-game-development', 'obsidian-cli',
                      'codeburn', 'condition-based-waiting'}
RETIRED_REF_SKIP_FILES = {'THIRD-PARTY-NOTICES.md', 'RETIRED-SKILLS.json'}


def markdown_lines(root):
    """(relative path, line number, line) for every canonical markdown the reference rules cover."""
    for dirpath, _, files in os.walk(root):
        for f in files:
            if not f.endswith('.md') or f in RETIRED_REF_SKIP_FILES or 'CHANGELOG' in f.upper():
                continue
            path = os.path.join(dirpath, f)
            try:
                with open(path, encoding='utf-8') as fh:
                    lines = fh.read().split('\n')
            except (OSError, UnicodeDecodeError):
                continue
            rel = os.path.relpath(path, root).replace(os.sep, '/')
            for i, line in enumerate(lines, 1):
                yield rel, i, line


def is_canonical(root):
    return os.path.basename(os.path.normpath(root)) == '_CANONICAL-SKILLS'


def retired_reference_fails(root):
    """FAIL for each canonical markdown that backticks a retired skill name."""
    import json
    here = os.path.dirname(os.path.abspath(__file__))
    reg = os.path.join(here, '..', 'BUNDLED-TOOLS', 'RETIRED-SKILLS.json')
    if not is_canonical(root) or not os.path.isfile(reg):
        return []
    with open(reg, encoding='utf-8') as fh:
        names = {r['name'] for r in json.load(fh).get('retired', [])} - RETIRED_REF_EXEMPT
    names -= {d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))}
    return ['%s:%d: names retired skill `%s` as a skill; point at its current home' % (rel, i, n)
            for rel, i, line in markdown_lines(root) for n in names if '`%s`' % n in line]


def bare_script_fails(root):
    """FAIL for a script named without `uabs` or a folder although uabs has a command for it.

    Only the scripts in uabs.py's command table: a maintainer command such as
    `python TOOLS/generate_manifest.py .` names its folder and stays legitimate.
    """
    if not is_canonical(root):
        return []
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import uabs
    except ImportError:      # the audit copied out on its own has no command table
        return []
    finally:
        sys.path.pop(0)
    alias = {script: name for name, (script, _) in uabs.TOOLS.items()}
    bare = re.compile(r'(?<![\w./\\-])(?<!uabs )(%s)(?![\w-])' % '|'.join(map(re.escape, sorted(alias))))
    return ['%s:%d: names %s, which is not on PATH; write `uabs %s`' % (rel, i, m.group(1), alias[m.group(1)])
            for rel, i, line in markdown_lines(root) for m in bare.finditer(line)]


def audit(root):
    fails, warns, rows = [], [], []
    if not os.path.isdir(root):
        fails.append('skills directory is missing or not a directory')
        return fails, warns, rows

    for sk in sorted(os.listdir(root)):
        p = os.path.join(root, sk, 'SKILL.md')
        if not os.path.isfile(p):
            continue
        raw = open(p, 'rb').read()

        if raw.startswith(b'\xef\xbb\xbf'):
            fails.append('%s: UTF-8 BOM before frontmatter -- description will not load' % sk)
            raw = raw[3:]

        try:
            txt = raw.decode('utf-8')
        except UnicodeDecodeError:
            fails.append('%s: invalid UTF-8 -- skill bytes cannot be trusted' % sk)
            continue
        m = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)$', txt, re.S)
        if not m:
            fails.append('%s: frontmatter block does not open' % sk)
            continue
        fm, body = m.group(1), m.group(2)
        ye = yaml_error(fm)
        if ye:
            fails.append('%s: invalid YAML frontmatter (strict loaders skip the skill): %s' % (sk, ye))

        dm =re.search(r'^description:\s*(.*?)(?=^\w+:|\Z)', fm, re.S | re.M)
        desc = ' '.join((dm.group(1) if dm else '').split())
        if not desc:
            fails.append('%s: no description -- skill is undiscoverable' % sk)
        if any(sig in desc for sig in MOJIBAKE):
            fails.append('%s: mojibake in description' % sk)

        bt, bl, dt = tokens(body), body.count('\n') + 1, tokens(desc)
        if bt > BODY_TOKENS or bl > BODY_LINES:
            warns.append('%s: body ~%.0f tok / %d lines (budget %d/%d) -- move detail to '
                         'reference files' % (sk, bt, bl, BODY_TOKENS, BODY_LINES))
        if dt > DESC_TOKENS:
            warns.append('%s: description ~%.0f token-equivalents -- large discovery entry' % (sk, dt))
        rows.append((sk, dt, bt, bl))
    fails.extend(retired_reference_fails(root))
    fails.extend(bare_script_fails(root))
    if not rows and not fails:
        fails.append('no SKILL.md files found; nothing was audited')
    return fails, warns, rows


def main():
    # Keep the host encoding; escape unprintable paths instead of crashing.
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='backslashreplace')
    roots = sys.argv[1:]
    if not roots:
        print(__doc__)
        return 2
    total_fail = 0
    for root in roots:
        print('=== %s ===' % root)
        fails, warns, rows = audit(root)
        if rows:
            t1 = sum(d + 12 for _, d, _, _ in rows)
            print('  %d skills | tier-1 index ~%.0f token-equivalents | tier-2 total ~%.0f token-equivalents (characters/4, not usage)'
                  % (len(rows), t1, sum(b for _, _, b, _ in rows)))
        for w in warns:
            print('  WARN  ' + w)
        for f in fails:
            print('  FAIL  ' + f)
        print('  RESULT: %s (%d fail, %d warn)\n'
              % ('PASS' if not fails else 'FAIL', len(fails), len(warns)))
        total_fail += len(fails)
    return 1 if total_fail else 0


if __name__ == '__main__':
    sys.exit(main())
