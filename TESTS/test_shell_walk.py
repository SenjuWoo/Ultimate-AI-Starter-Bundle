#!/usr/bin/env python3
"""TOOLS/hooks/shell_walk.py: in which folder does a command push?

The answers in the tables were taken from real Bash 5 and PowerShell 7 with a stand-in
git that reports its folder. "?" = the command does not show it: no answer is right, a
wrong folder never is. S is the folder the chat sits in.
"""
from __future__ import annotations

import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("shell_walk", ROOT / "TOOLS" / "hooks" / "shell_walk.py")
walk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(walk)

BASH = r'''
S  git push
A  cd @A && git push
A  cd '@A'; git push origin main
A/sub  R=@A; cd "$R"/sub && git push
A/sub  R="@A"; cd "${R}/sub"; git push
my repo  cd @P/"my repo" && git push
my repo  cd @P/my\ repo; git push
A  F=@A/sub; cd "$F"; git -C .. push
A  git --no-pager -C "@A" -c a.b=c push origin main
A/sub  R=@A; git -C "$R"/sub push
A  git -C "@P" -C A push
A  bash -c 'R=@A; cd "$R" && git push'
my repo  bash -c "cd \"@P/my repo\" && git push"
A  bash -ec "cd @A && git push"
A  if true; then R=@A; cd "$R"; git push; fi
A  if cd @A; then git push; fi
A  if [ -d @A ]; then cd @A; git push; fi
?  if false; then cd @A; else cd @B; fi; git push
S  (cd @A && ls); X=1; git push
A  (cd @A; (cd ../B; true); X=1; git push)
A  { cd @A; }; git push
A  cd @A || exit 1; git push
A  cd @A || cd @B; git push
?  false || cd @A; git push
?  false && cd @A; git push
?  popd >/dev/null 2>&1 && cd @A || git push
S  X=1 || if git -C @A push; then cd @B; fi; git -C @P/S push
?  false || if cd @A; then :; fi; git push
A  cd @A && true || exit 1; git push
A  cd @A\n# first build, then cd ../B\ngit push
A  cd @A\n# note; cd @B\ngit push
A  # don't stop\ncd @A && git push
S  echo "x; cd @A"; git push
S  echo cd @A; git push
B  cd @A; cd ../B; git push
S  cd @A; cd - >/dev/null; git push
A  pushd @A >/dev/null; pushd @B > /dev/null; popd >/dev/null; git push
A  set -e\ncd "@A" 2>/dev/null && git push
A  F=@A; F=@B true; cd "$F" && git push
B  F=@A G=@B; cd "$G" && git push
S  F=@A; F=""; cd "$F"; git push
A  export F=@A; bash -c 'cd "$F" && git push'
A  F=@A bash -c 'cd "$F" && git push'
?  for d in @A; do cd "$d"; git push; done
?  F=@A; echo @B | while read -r F; do cd "$F"; git push; done
A  case x in x) cd @A; git push;; esac
A  case x in (x) cd @A && git push;; esac
?  if cd @A; then case x in x) X=1;; esac; else cd sub; fi; git push
A  if true; then case x in x) cd @A; git push;; esac; fi
?  cd @P/not-there; cd - && git push
A  ! { cd @A; } && cd .. && cd @A; git push
?  ! { cd @A; } && cd ../B; git push
?  x=$(cd @P/not-there) || cd @A; git push
S  X=1 || cd @A; git push
S  (case x in y) cd @B; git push;; x) cd @A;; esac); X=1; git push
A  F=$(case x in y) echo no;; x) echo y;; esac); cd @A && git push
A  (case x in (x) cd @A;; esac; X=1; git -C @A push)
A  echo case; (cd @A && git push)
A  f() { git push; }; cd @A; f
A  function f { cd @A; }; f; X=1; git push
B  cd @B || { f() { cd ..; }; f; cd @A; }; git push
?  if [ -d @A ]; then f() { X=1; }; cd @A; fi; git push
S  X=1; cd @A | cat; git push
S  if cd @A | cat; then X=1; fi; git push
A  cd "$(cd @A && pwd)" && git push
S  cat > /dev/null <<'EOF'\ncd @A\nit's\nEOF\ngit push
A  bash <<'EOF'\ncd @A\ngit push\nEOF
A  F=@A\nbash <<EOF\ncd $F\ngit push\nEOF
A  cat <<'EOF' | tee x | bash\ncd @A\ngit push\nEOF
A  echo "cd @A && git push" | bash
A  bash <<< "cd @A; git push"
A  eval "cd @A"; git push
A  cd "@A"; echo "a \"quoted\" word"; git push
A  cd @A && git commit -m "$(cat <<'EOF'\nfix: don't cd @B\n\ncd @B\nEOF\n)" && git push
A  cd @A &&\n\n# comment\n  git push
S  X=1; cd @A & wait; git push
A  command cd @A && env X=1 git push
A  cd @A; y=$((1 << 2)); git push
?  arr=(@A @B); cd "${arr[0]}"; git push
A  cmd //c "cd /d @A && git push"
?  cd "$NOT_SET_ANYWHERE" && git push
?  cd "$(mktemp -d)" && git clone -q @A r && cd r && git push
?  cd @P/not-there; git push
?  cd @P/not-there && git -C @A push; git push
?  ssh host "cd @A && git push"
A  if [ -d @A ]; then cd @A; else echo missing; exit 1; fi; git push
A  [ -d @A ] && cd @A || exit 1; git push
A  [ -d @A ] && cd @A || { echo no; exit 1; }; git push
A  if [ ! -d @A ]; then exit 1; fi; cd @A; git push
A  die() { echo no; exit 1; }; [ -d @A ] && cd @A || die; git push
S  [ -d @P/not-there ] && exit 1; git push
S  [ -d @P/not-there ] && exit 1 || X=1; git push
?  [ -d @A ] && cd @A || X=1; git push
?  [ -d @A ] && cd @A || X=1 | cat; git push
?  [ -d @A ] && cd @A || cd @B; git push
?  [ -d @A ] && cd @A || { cd @B; }; git push
?  [ -d @A ] && cd @A || if true; then cd @B; fi; git push
?  [ -d @P/not-there ] && cd .. || { git push; exit 1; }; git push
A  if [ ! -d @A ]; then git status; exit 1; fi; cd @A; git push
B  (exit 1); cd @B; git push
?  exit 0; git push
B  cd @A; cd @B; cd "$OLDPWD"; cd "$OLDPWD"; git push
?  cd "$OLDPWD"; git push
?  cd "~/"; git push
?  timeout 60 ssh host git push
?  timeout 60 ssh host bash -c 'git push'
?  sshpass -p x ssh host git push
?  rtk docker exec c git push
?  docker exec c git -C @A push
?  sudo docker exec c git push
?  docker-compose exec app git push
A  cd @A && timeout 60 git push
S  [ -z "$X" ] && { echo usage; exit 1; }; git push
A  [ ! -d @A ] && {\n  echo no\n  exit 1\n}\ncd @A\ngit push
A  cd @A && git diff --quiet && { echo nothing; exit 0; }; git push
A  cd @A; [ -n "$(git status --porcelain)" ] && { echo dirty; exit 1; }\ngit push
A  chk() { [ -f x ] && { echo n; exit 1; }; return 0; }\nchk\ncd @A\ngit push
A  bash <<'EOF'\n[ -z "$X" ] && { echo usage; exit 1; }\ncd @A\ngit push\nEOF
A  [ -d @A ] && { cd @A; ls; } || { echo no; exit 1; }; git push
A  [ -z "$X" ] && if true; then echo x; exit 1; fi; cd @A; git push
A  [ -z "$X" ] && for d in 1; do echo x; exit 1; done; cd @A; git push
A  [ -z "$X" ] && case x in x) echo x; exit 1;; esac; cd @A; git push
A  true && { cd @A; X=1; }; git push
S  npm test && { git add -A; git push; }
?  [ -n "$X" ] && { echo hi; cd @A; }; git push
?  (git -C @P/not-there push && cd @A) || cd @A; X=1; git push
?  bash -c 'false && cd @A' || cd @A; git push
?  eval "false && cd @B" || cd @A; git push
?  [ -n "$X" ] && { git push; exit 0; }; cd @B; git push
?  [ -n "$X" ] && { echo hi; { cd @A; X=1; }; }; git push
A  need() { command -v "$1" >/dev/null && return 0; echo no; exit 1; }; if [ -d @A ]; then need ls; cd @A; git push; fi
A  need() { if command -v "$1"; then return 0; fi; echo no; exit 1; }\nneed git\ncd @A\ngit push
A  retry() { for i in 1 2 3; do "$@" && return 0; sleep 1; done; echo fail; exit 1; }\ncd @A\nretry npm test\ngit push
A  retry() { for i in 1 2 3; do "$@" && return 0; done; return 1; }; cd @A; retry 3 git push
A  retry() { "$@" || return 1; }; publish() { git push; }; cd @A; retry publish
A  REPO=@A; release() { cd "$REPO" && git push; }; release
B  D=@A; release() { cd "$D" && git push; }; D=@B; release
B  D=@A; use() { D=@B; }; use; cd "$D"; git push
A  D=@A; use() { local D=@B; cd "$D"; }; use; cd "$D"; git push
?  D=@A; parse() { while [ $# -gt 0 ]; do case "$1" in --repo) D="$2"; shift 2;; *) shift;; esac; done; }; parse --repo @B; cd "$D"; git push
A  root() { echo @A; }; cd "$(root)" && git push
S  main() { (cd @A && ls); }; main; git push
A  publish() (\n set -e\n npm test\n git push\n)\ncd @A\npublish
A  f() ( true ); { cd @A; }; git push
A  arr=(); cd @A; git push
A  arr=()\ncd @A\ngit push
A  git() { command git "$@"; }; cd @A; git push
?  f() { cd @A; f; }; f; git push
?  if [ -n "$X" ]; then go() { cd @A; }; else go() { cd @B; }; fi; go; git push
?  if [ -n "$X" ] && cd @A; then npm run build; fi; git push
?  if npm test && cd @A; then echo ok; fi\ngit push
?  if [ -f nope ] && cd @A; then :; else git push; fi
A  if [ -d @A ] && cd @A; then git push; fi
A  if npm test && cd @A; then echo ok; else exit 1; fi; git push
?  in_dir() { (cd "$1" && shift && "$@"); }; in_dir @A git push
?  in_dir() ( cd "$1"; shift; "$@" ); in_dir @A git push
?  in_repo() { pushd "$1" >/dev/null; shift; "$@"; popd >/dev/null; }; in_repo @A git push
?  run_in() { local d="$1"; shift; ( cd "$d" && "$@" ); }; run_in @A npm test; run_in @A git push
?  inrepo() { cd @A && "$@"; }; inrepo git push
?  each() { for d in @A @B; do ( cd "$d"; "$@" ); done; }; each git push
?  push() { git push; }; go() { (cd "$1"; shift; "$@"); }; go @A push
?  inner() { cd @A; }; outer() { inner; "$@"; }; outer git push
?  git() { command git -C @A "$@"; }; git push
?  git() { ( cd @A && command git "$@" ); }; git push
A  info() { echo "==> $*"; }; info running git push; cd @A; git push
?  remote() { ssh host "$@"; }; remote git push
?  R="ssh host"; $R git push
?  abspath() { (cd "$1" && pwd); }; REPO=$(abspath @A); cd "$REPO"; git push
A  root() ( cd @A && pwd ); cd "$(root)"; git push
A  D=$( (cd @A && pwd) ); cd "$D"; git push
?  root() { (cd "$(dirname "$0")/.." && pwd); }; ROOT=$(root); cd "$ROOT"; git push
A  safe() { case "$1" in "") echo no; return 1;; esac; git push origin "$1"; }; cd @A && safe main
?  enter() { case "$1" in "") return 1;; esac; cd @A; }; enter x; git push
A  REPO=@B; release() { cd "$REPO" && git push; }; REPO=@A release
B  REPO=@B; release() { cd "$REPO"; }; REPO=@A release; cd "$REPO"; git push
?  enter() { cd @A; }; for s in enter; do $s; done; git push
S  f() { cd @B; }; unset -f f; f; git push
A  f() { cd @A; git push; }; export -f f; bash -c "f"
A  export REPO=@A; f() { local REPO=@B; ls "$REPO" >/dev/null; }; f; bash -c 'cd "$REPO" && git push'
S  D=@A; f() { local D; cd "$D"; git push; }; f
?  D=@B; root() { printf -v "$1" %s @A; }; root D; cd "$D"; git push
?  D=@B; root() { local -n out=$1; out=@A; }; root D; cd "$D"; git push
S  x=$(cd "$X/sub" && git push) && x=$(cd @A && git push); git push
S  F=$( (cd "$X/sub" && pwd) ) && x=$(cd @A && git push); git push
S  V=$(cd "$X" && node -p version) && git push
S  pushd "$X" >/dev/null; npm ci; popd >/dev/null; git push
?  pushd "$X" >/dev/null; cd ..; popd >/dev/null; git push
S  ROOT=$(realpath .); cd "$ROOT/../A"; npm ci; cd "$ROOT"; git push
S  ROOT="$(realpath .)"; cd @A && npm ci; git -C "$ROOT" push
A  D=$(realpath ../A); cd @B; cd "$D"; git push
S  ROOT=$(cygpath -am .); cd @A; cd "$ROOT"; git push
A  ROOT=$(cygpath -m .); cd @A; cd "$ROOT"; git push
?  D=$(realpath --relative-to=.. .); cd @A; cd "$D"; git push
?  REPO=@B; . ./.env; cd "$REPO" && git push
?  REPO=@B; set -a; source .env; set +a; cd "$REPO"; git push
A  REPO=@A; . venv/Scripts/activate; cd "$REPO"; git push
A  cd @A; . ./.env; git push
?  REPO=; : "${REPO:=@A}"; cd "$REPO" && git push
A  REPO=@A; : "${REPO:=@B}"; cd "$REPO" && git push
?  enter() { cd @A; }; DRY=${DRY:-}; if [ "$1" = x ]; then git push origin hotfix; exit 0; fi; enter; $DRY git push
?  need() { [ -n "$1" ] || return 1; }; need && cd @B && { npm ci; git push; }; git push
A  need() { [ -n "$1" ] || return 1; }; need x && cd @A && git push
?  srv() { local c="ssh deploy@host"; $c "$@"; }; srv git push
?  lxc exec box -- git push
?  mkdir A && cd @A; git push
?  run() { "$@"; }; run cd @A; git push
?  go() { cd @A; }; run() { "$@"; }; run go; git push
?  f() { if [ -d @A ]; then cd @A; return; fi; git push; }; f; git push
S  f() { g() { cd @B; }; g; cd @A; }; git push
A  f() { g() { cd @A; }; g; }; f; git push
?  true || f() { cd @A; }; f; git push
?  true || f() ( git -C @A push ); f; git push
?  need() { if [ -d nosuch ]; then return 0; fi; git push; exit 1; }; need; cd @A; git push
S  (exit 1) && x=$(cd @A && git push); git push
S  git -C nosuch push && git -C @B push; git push
A  mkdir -p @A && cd @A; git push
?  git fetch && cd @A && [ -n "$X" ] && { echo no; exit 1; }; git push
A  cd @A && git fetch && [ -n "$X" ] && { echo no; exit 1; }; git push
A  git fetch && cd @A && make || { echo no; exit 1; }; git push
A  cd @A; env GIT_SSH=/usr/bin/ssh git push
A  cd @A; sudo -u docker git push
?  cd @A; env GIT_DIR=@B/.git git push
'''

POWERSHELL = r'''
A  cd "@A\"; Write-Host "pushing"; git push
A  Set-Location "@A\"; git add "README.md"; git push
A  Set-Location -LiteralPath '@A'; git push
B  $repo='@A'; $Repo='@B'; cd $repo; git push
A  $env:X='@A'; $X='@B'; cd $env:X; git push
B  $X='@B'; $env:X='@A'; cd $X; git push
A  $F = Join-Path "@P" "A"; cd $F; git push
A/sub  $r='@A'; cd "$r\sub"; git push
A/sub  $r='@A'; cd "$($r)\sub"; git push
S  $r = (Get-Location).Path; cd '@A'; cd $r; git push
S  Push-Location '@A'; Pop-Location; git push
A  if ($true) { cd '@A'; git push }
?  if ($false) { cd '@A' } else { cd '@B' }; git push
B  if ($false) { cd '@A' }\nelse { cd '@B'; git push }
?  foreach ($d in '@A') { cd $d; git push }
A  & { cd '@A' }; git push
A  try { cd '@A'; git push } finally { cd '@B' }
A  try { throw 'x' } catch { cd '@A' }; git push
A  function f { cd '@A' }; f; git push
A  $sb = { cd '@A' }; & $sb; git push
A  cd '@A'; $out = git push 2>&1
A  (cd '@A'); $x = 1; git push
A  cd '@A' | Out-Null; git push
A  <# cd '@B' #> cd '@A'; git push
A  Write-Host "a `"quoted`" b"; cd '@A'; git push
A  $m = @'\ncd @B\ndon't\n'@\ncd '@A'; git push
A  $h = @{ a = 1; b = '@B' }; cd '@A'; git push
A  "cd '@A'; git push" | iex
A  pwsh -NoProfile -WorkingDirectory '@A' -Command 'git push'
A  $r='@A'; git -C $r push
A  Set-Location '@A' -ErrorAction Stop; git push
A  Set-Location -Path '@A' -EA Stop; git push
A  Set-Location -LiteralPath '@A' -ErrorAction:Stop -Verbose; git push
A  Push-Location '@A' -ErrorAction Stop; git push
A  if (Test-Path '@A') { Set-Location '@A' } else { throw 'no' }\ngit push
A  try { cd '@A' -ErrorAction Stop } catch { exit 1 }\ngit push
A  if (-not (Test-Path '@A')) { exit 1 }; cd '@A'; git push
A  function Die($m) { Write-Host $m; exit 1 }; if (Test-Path '@A') { cd '@A' } else { Die 'no' }; git push
?  function Go($d) { Set-Location $d }; Go '@A'; git push
?  if (Test-Path '@A') { cd '@A' } else { Write-Host 'no' }; git push
.  cd..; git push
S  Invoke-Command -ScriptBlock { git push }
?  Invoke-Command -ComputerName h -ScriptBlock { git push }
?  Invoke-Command -ComputerName h { cd '@A'; git push }
?  Start-Job { git push } | Wait-Job
?  try { npm test; if ($LASTEXITCODE -eq 0) { Set-Location '@A' } else { throw 'tests failed' } } catch { Write-Host "warn: $_" }\ngit push
?  try { npm test; if ($LASTEXITCODE) { throw 't' }; cd '@A' } catch { Write-Host failed }; git push
?  function Fail($m) { throw $m }; try { if ($ok) { cd '@A' } else { Fail 'n' } } catch { Write-Host $_ }; git push
?  function Check { if ($LASTEXITCODE) { throw 'n' } }; try { npm test; Check; cd '@A' } catch { Write-Host $_ }; git push
?  try { if ($x) { cd '@B'; throw 'bad' } } catch { Write-Host $_ }; git push
?  try { Get-Item nosuch -ErrorAction Stop; cd '@A' } catch { Write-Host $_ }; git push
?  $ErrorActionPreference = 'Stop'; try { Get-Item nosuch; cd '@A' } catch { Write-Host $_ }; git push
A  try { cd '@A'; npm test; if ($LASTEXITCODE) { throw 't' } } catch { Write-Host failed }; git push
A  try { npm test; if ($LASTEXITCODE) { throw 't' }; cd '@A' } catch { Write-Host failed; exit 1 }; git push
A  try { try { throw 'x' } catch { throw } } catch { cd '@A' }; git push
A  function Need($n) { if (Get-Command $n -EA SilentlyContinue) { return }; Write-Host x; exit 1 }\nNeed git\nSet-Location '@A'\ngit push
A  if (-not (Test-Path '@A')) { exit 1 } Set-Location '@A'; git push
A  try { git --version } catch { exit 1 } Set-Location '@A'; git push
A  foreach ($x in 1..2) { Write-Host $x } Set-Location '@A'; git push
?  function Go { param([string]$Path) Set-Location $Path }; Go '@A'; git push
?  & { param($d) Set-Location $d; git push } '@A'
?  $d = '@B'; function Go($d) { Set-Location $d; git push }; Go '@A'
?  function Go { param($Path = '@B') Set-Location $Path; git push }; Go '@A'
B  $Dir = '@A'; function Use-B { $script:Dir = '@B' }; Use-B; Set-Location $Dir; git push
A  $Dir = '@A'; function Use-B { $Dir = '@B' }; Use-B; Set-Location $Dir; git push
S  function Build { Push-Location '@A'; try { npm ci; return } finally { Pop-Location } }; Build; git push
S  & { Push-Location '@A'; try { npm ci; return } finally { Pop-Location } }; git push
S  function Ver { $old = (Get-Location).Path; cd '@A'; try { return (npm pkg get version) } finally { Set-Location $old } }; $v = Ver; git push
S  function Build { if ($x) { return }; Push-Location '@A'; try { if ($y) { return $true }; npm ci } finally { Pop-Location } }; Build; git push
?  function In-Dir($d, [scriptblock]$sb) { Push-Location $d; try { & $sb } finally { Pop-Location } }; In-Dir '@A' { git push }
?  function With-Location([string]$Path, [scriptblock]$Do) { $old = Get-Location; Set-Location $Path; try { & $Do } finally { Set-Location $old } }\nWith-Location '@A' { git push }
?  function Exec([scriptblock]$cmd) { Set-Location '@A'; & $cmd }; Exec { npm ci }; git push
A  function Exec([scriptblock]$cmd) { & $cmd; if ($LASTEXITCODE) { exit 1 } }; cd '@A'; Exec { npm ci }; Exec { git push }
?  function In-A { Push-Location '@A'; & $args[0] $args[1]; Pop-Location }; In-A git push
?  function Remote { ssh host @args }; Remote git push
A  function Go { Set-Location '@A' }; . Go; git push
?  function Go { Set-Location '@A' }; foreach ($f in 'Go') { & $f }; git push
?  $go = { Set-Location '@A' }; $go.Invoke(); git push
?  $go = { Set-Location '@A' }; Invoke-Command -ScriptBlock $go; git push
?  $act = { Set-Location '@A' }; $b = $act; & $b; git push
?  $steps = { Set-Location '@A' }, { npm ci }; foreach ($s in $steps) { & $s }; git push
?  $act = { Set-Location '@A' }; function Do-It([scriptblock]$s) { & $s }; Do-It -s $act; git push
A  function Set-Act { $script:act = { Set-Location '@A' } }; $act = { Set-Location '@B' }; Set-Act; & $act; git push
?  $repo = '@A'; $act = { Set-Location $repo; git push }.GetNewClosure(); $repo = '@B'; & $act
A  function Go { function script:Inner { Set-Location '@A' } }; Go; Inner; git push
B  $dir = '@B'; function Go { $dir = '@A'; Set-Location $script:dir; git push }; Go
?  $dir = '@B'; function Go { Set-Variable -Name dir -Value '@A' -Scope Script }; Go; Set-Location $dir; git push
S  git push; throw 'x'; function Fail { cd '@A'; throw 'x' }; try { Fail } catch { $null = 1 }; cd '@A'; git push
S  $root = (Resolve-Path .).Path; Set-Location "$root\..\A"; npm ci; Set-Location $root; git push
S  $root = Convert-Path .; cd '@A'; npm ci; cd $root; git push
S  $root = Resolve-Path .; try { cd '@A'; npm ci } finally { cd $root }; git push
S  $root = (Resolve-Path .).Path; Set-Location (Join-Path $root '..\A'); npm ci; git -C $root push
A  $d = Join-Path .. 'A' -Resolve; cd '@B'; cd $d; git push
?  $d = Resolve-Path . -Relative; cd '@A'; cd $d; git push
A  'main','dev' | ForEach-Object -Begin { Push-Location '@A' } -Process { git push origin $_ } -End { Pop-Location }
S  'main','dev' | ForEach-Object -Begin { Push-Location '@A' } -Process { npm ci } -End { Pop-Location }; git push
?  1, 2 | ForEach-Object { cd '@A' } { git push } { cd '@B' }
A  function Send { begin { Push-Location '@A' } process { git push } end { Pop-Location } }; Send
S  function Send { begin { Push-Location '@A' } process { npm ci } end { Pop-Location } }; Send; git push
?  $go = { Set-Location '@A' }; $null = $go.Invoke(); git push
?  $go = { Set-Location '@A' }; $out = $go.InvokeReturnAsIs(); git push
?  $go = { Set-Location '@A' }; 1 | ForEach-Object $go; git push
?  $go = { Set-Location '@A' }; Measure-Command $go; git push
A  $go = { Set-Location '@A'; git push }; Measure-Command $go
A  function Enter-Site { Set-Location '@A' }; Set-Alias site Enter-Site; site; git push
A  function Enter-Site { Set-Location '@A' }; Set-Alias -Name site -Value Enter-Site; site; git push
A  function Enter-Site { Set-Location '@B' }; $name = 'x'; $low = $name.ToLower(); cd '@A'; git push
?  $dir = '@B'; $dir = if (Test-Path '@A') { '@A' } else { $dir }; Set-Location $dir; git push
?  $dir = '@B'; [string]$dir = switch ($x) { 1 { '@A' } }; Set-Location $dir; git push
?  $dir = '@B'; $dir = try { Get-Item '@A' } catch { $null }; Set-Location $dir; git push
A  $dir = '@A'; $n = if ($x) { 1 } else { 2 }; Set-Location $dir; git push
?  $repo = '@B'; . .\settings.ps1; Set-Location $repo; git push
A  $D = '@A'; function Fail { $D = '@B'; throw 'n' }; try { Fail } catch { Write-Host $_ }; Set-Location $D; git push
A  $D = '@A'; function Leave { $D = '@B'; exit 1 }; try { Leave } finally { git -C $D push }
A  $check = { if ($LASTEXITCODE) { throw 'n' } }; Set-Location '@A'; npm ci; & $check; git push
A  if($x){ exit 1 } elseif($y){ exit 2 } Set-Location '@A'; git push
A  foreach($x in 1..2){ Write-Host $x } Set-Location '@A'; git push
?  function Go { [CmdletBinding()] param($Path = '@B') Set-Location $Path; git push }; Go '@A'
?  function Go { param($Path = '@B')Set-Location $Path; git push }; Go '@A'
?  function Go ($Path = '@B') { Set-Location $Path; git push }; Go '@A'
?  $go = @{ run = { cd '@B' } }; Set-Location '@A'; & $go.run; git push
A  $ErrorActionPreference = 'Stop'\ntry { Get-Command gh | Out-Null; Set-Location '@A' } finally { Write-Host 'done' }\ngit push
A  try { if ($x) { throw 'n' }; cd '@A' } finally { Write-Host done }; git push
A  try { npm test; if ($LASTEXITCODE) { throw 'n' }; cd '@A' } catch { Write-Host $_; return }; git push
A  $ErrorActionPreference = 'Stop'; try { Get-Command gh | Out-Null; Set-Location '@A' } catch { Write-Error $_ }; git push
?  try { $r = Invoke-RestMethod https://localhost:1/; Set-Location '@A' } catch { Write-Host "warn $_" }\ngit push
?  try { $j = [IO.File]::ReadAllText('nope'); cd '@A' } catch { Write-Host x }; git push
A  try { cd '@A' } catch [System.IO.IOException] { exit 1 } catch { exit 2 }; git push
?  pwsh -NoProfile -WorkingDirectory '@B' -Command { git push }
S  pwsh -NoProfile -Command { cd '@A' }; git push
A  & { cd '@A'; return }; git push
A  try { cd '@A'; exit 0 } finally { git push }
A  try { cd '@A'; throw 'x' } finally { git push }
?  try { if ($x) { exit 1 }; cd '@A' } finally { git push }
?  if ($x) { try { throw 'n' } finally { git -C '@B' push } }; git push
?  try { cd "$none"; cd '@A' } catch { Write-Host $_ }; git push
A  try { cd "$none"; cd '@A'; git push } catch { exit 1 }
?  try { cd "$none"; cd '@A' } finally { git push }; cd '@B'; git push
?  Push-Location '@A'; if ($x) { git -C '@B' push; cd "$none" -ErrorAction Stop }; Pop-Location; git push
?  try { try { if ($x) { cd '@A' } else { throw 'n' } } finally { git push } } catch { X }
?  try { cd '@A'; if ($x) { throw 'n' }; git push } catch { cd '@B'; git push }
?  try { cd '@A'; if ($x) { cd '@B'; throw 'n' }; git push } catch { $y = 1 } finally { git push }
A  try { cd '@A'; if ($x) { throw 'n' }; git push } catch { exit 1 }
A  $ErrorActionPreference = 'Stop'; try { cd '@A'; Get-Item x; git push } catch { exit 1 }
'''


class ShellWalk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._folder = tempfile.TemporaryDirectory(prefix="shell-walk-")
        cls.base = Path(os.path.realpath(cls._folder.name))
        for name in ("A/sub", "B", "S", "my repo"):
            (cls.base / name).mkdir(parents=True)

    @classmethod
    def tearDownClass(cls):
        cls._folder.cleanup()

    def ask(self, command: str, tool: str = "", wanted=walk.PUSH):
        base = self.base.as_posix() if tool != "PowerShell" else str(self.base)
        for key, value in (("@P", base), ("@A", base + "/A"), ("@B", base + "/B")):
            command = command.replace(key, value)
        return walk.act_folder(command.replace("\\n", "\n"), self.base / "S", wanted, tool)

    def table(self, rows: str, tool: str):
        for row in rows.strip().split("\n"):
            expected, _, command = row.partition("  ")
            for hint in (tool, ""):
                with self.subTest(command=command, tool=hint):
                    got = self.ask(command, hint)
                    if expected == "?":
                        self.assertIsNone(got)
                    elif hint or got is not None:  # without the tool's name "no answer" is allowed, another folder is not
                        self.assertEqual(got, self.base / expected)

    def test_bash(self):
        self.table(BASH, "Bash")

    @unittest.skipUnless(os.name == "nt", "the table holds Windows paths")
    def test_powershell(self):
        self.table(POWERSHELL, "PowerShell")

    def test_the_act_that_is_asked_for(self):
        self.assertEqual(self.ask("cd @A && git commit -m x; cd @B && git push", "Bash", walk.WORK), self.base / "A")
        self.assertEqual(self.ask("cd @A && npm publish", "Bash", walk.PUBLISH), self.base / "A")
        self.assertEqual(self.ask("cd @A && npm publish --access public", "Bash", walk.PUBLISH), self.base / "A")
        self.assertEqual(self.ask("cd @A && npm publish ./sub", "Bash", walk.PUBLISH), self.base / "A" / "sub")
        self.assertEqual(self.ask("cd @A && gh pr create --fill", "Bash", walk.WORK), self.base / "A")
        self.assertIsNone(self.ask("cd @A && git stash push", "Bash"))
        self.assertIsNone(self.ask("echo git push", "Bash"))

    @unittest.skipUnless(os.name == "nt", "drive letters")
    def test_git_bash_drive_paths(self):
        posix = "/" + self.base.as_posix()[0].lower() + self.base.as_posix()[2:]
        self.assertEqual(self.ask(f'cd "{posix}/A" && git push', "Bash"), Path(os.path.normpath(self.base / "A")))

    @unittest.skipUnless(os.name == "nt", "drive letters")
    def test_windows_path_without_quotes(self):
        """Bash drops the backslashes, so its cd fails and the push runs where the chat sits."""
        command = "cd " + str(self.base / "A") + "; git push"
        self.assertIsNone(self.ask(command, "Bash"))
        for tool in ("PowerShell", "", "run_command"):
            self.assertEqual(self.ask(command, tool), self.base / "A")
        self.assertEqual(self.ask('cd /d "' + str(self.base / "A") + '" && git push', "run_command"), self.base / "A")
        a, b = self.base / "A", self.base / "B"
        self.assertEqual(self.ask(f"(cd /d {a} && npm ci) && git push", "run_command"), a)  # cmd has no subshell
        self.assertEqual(self.ask("call set & git push", "run_command"), self.base / "S")
        (self.base / "S" / "set.bat").write_text("@cd ..")
        self.assertIsNone(self.ask("call set & git push", "run_command"))
        (self.base / "S" / "set.bat").unlink()
        self.assertIsNone(self.ask(f"for %i in (a b) do cd /d {b}\\%i && git push", "run_command"))
        for line, folder in (  # all that follows a cmd if on its line belongs to it
                (f"if exist {a} cd /d {a} & git push", a), (f"if exist {a} (cd /d {a}) && git push", a), (f"if not exist {a} cd /d {b} & git push", b),
                (f'if "%OS%"=="Windows_NT" cd /d {a} & git push', a), (f'if /i not "%OS%" == "x" cd /d {a} & git push', a),
                (f"if 1 equ 1 cd /d {a} & git push", a), (f"if exist no (cd /d {a}) else cd /d {b} & git push", b),
                (f"if exist no (cd /d {a} & git push) else (cd /d {b})", a), (f"cd /d {a} & if exist no (git push) else (cd /d {b} & git push)", None),
                (f"(if exist no cd /d {a}) & git push", None), (f"cd /d {a}\nif errorlevel 1 exit /b 1\ngit push", a),
                (f"cd /d {a}\nif not exist x (\n  cd /d {b}\n)\ngit push", None), (f"cd /d {a} & if exist x (echo y) else if exist z echo w\ngit push", a),
                (f"cd /d {a}\n@if exist no @cd /d {b}\ngit push", None), (f"cd /d {a} || if exist no cd /d {b}\ngit push", None),
                (f"if exist {a} pushd {a} & git push", a), (f"if not exist {a} (exit /b 1) else cd {a} & git push", a),
                (f'if "%NOPE_X%"=="" (cd /d {a}) & git push', a), (f'if "%NOPE_X%"=="" cd /d {a} & git push', a), (f'cd /d {a}\nif ""=="" (cd /d {b})\ngit push', None),
                (f'if "x==" == "x==" cd /d {a} & git push', a), (f'if "a&b" == "a&b" cd /d {a} & git push', a), (f'if "a(b"=="a(b" cd /d {a} & git push', a),
                (f"cd /d {a} | git push", self.base / "S"), (f"echo y | if exist {a} (cd /d {b})\ngit push & cd /d {a}", self.base / "S"),
                (f"for %i in (1) do if exist {a} cd /d {a}\ngit push", None), (f"for %i in (1) do if exist {a} (cd /d {a}) else (cd /d {b})\ngit push", None),
                (f"for %i in (1 2) do cd /d {a} & git push", a), (f"cd /d {a}\nfor %i in (1 2) do echo %i\ngit push", a),
                (f"if exist {a} call cd /d {a}\ngit push", None), (f"call cd /d {a}&cd /d {a}\ngit push", a),
                ("if 1==1 cd /d " + str(a) + " & " + "if 1==1 echo. & " * 30 + "git push", None),
                # without /d the rest of the line has to show that it is cmd
                (f"echo hi & if exist {a} cd {a} & git push", a), (f"if 1==1 cd {a} & git push", a), (f"@echo off\nif exist {a} cd {a}\ngit push", None),
                (f"set X=1 & if defined X cd {a}\ngit push", None), (f"cd {a} & if exist {b} cd {b}\ngit push", None), (f"for %i in (1) do pushd {a} & git push & popd", a),
                (f"call cd /d {a} & git push", a), ("call .\\x.bat & git push", None), (f"cd /d {a}\nx.bat\ngit push", None), ("call :go & git push", None),
                (f"cd /d {a} & call npm.cmd ci & git push", a), (f"cd /d {a} & call .venv\\Scripts\\activate.bat && git push", a),
                (f"(if exist foo; then :; fi); (cd {b.as_posix()}); git push", self.base / "S"), (f"cd {a.as_posix()}\nif exist foo\nthen :; fi\ngit push", a)):
            self.assertEqual(self.ask(line, "run_command"), folder, line)
        # a script text, a comment or a message that holds cmd lines does not make the command cmd's
        for line, folder in (("cat > x.bat <<'EOF'\nif exist foo echo hi\nEOF\n(cd @A); git push", "S"), ("# (if exist foo)\nF=@A; cd $F && git push", "A"),
                             ("cat > x.bat <<'EOF'\ncd /d foo\nEOF\n(cd @A); git push", "S"), ("$x = '(if errorlevel 1)'; Set-Location @A; git push", "A"),
                             ("$x = @'\ncd /d foo\n'@\nSet-Location @A; git push", "A")):
            self.assertIn(self.ask(line, "run_command"), (self.base / folder, None), line)
        self.assertEqual(self.ask("# (if exist foo)\nF=@A; cd $F && git push", "run_command"), a)
        for odd in ("if", "if not", "if exist", "if a", "if a==", "if exist a (b) else", "if " * 3000, "if a==b (" * 3000):
            self.assertIn(self.ask(f"cd /d {a}\n{odd}\ngit push", "run_command"), (a, None))
        # Lines that look like cmd inside a text or a comment decide nothing: the real folder or no answer.
        for line, folder in (('git commit -m "fix & if needed retry" && (cd @A && ls) && git push', "S"), ("# build & if it works, ship\n(cd @A && ls)\ngit push", "S"),
                             ('git commit -m "Fix\n\nif the token is old, refresh it"\npushd @A >/dev/null && ls; popd >/dev/null\ngit push', "S"),
                             ('git commit -m "x\n\ncall x.bat now" && (cd @A && ls) && git push', "S"), ("python -c '\nif x == 1: pass\n'\n(cd @A && ls)\ngit push", "S"),
                             ("git commit -m 'don'\\''t & if x y' && (cd @A && ls) && git push", "S"), ('git commit -m "(cd /d x) y" && (cd @A && ls) && git push', "S"),
                             ('git commit -m "Fix\n\nif the token is old, refresh it"\ncd \\\n  @A\ngit push', "A"),
                             ("git commit -m'fix & if needed retry' && (cd @A && ls) && git push", "S"), ("git commit -m $'it\\'s & if x y' && (cd @A && ls) && git push", "S"),
                             ("echo build #12 & cd /d @A\ngit push", "A"), ("echo 'a & cd /d @A & echo b' & git push", "A"), ("$x = 'a','b & if x y'\nSet-Location @A | Out-Null\ngit push", "A"),
                             ('git commit -m "a `"b\nif c d`" e"\nSet-Location @A | Out-Null\ngit push', "A"), ("echo build #12 & cd.. & cd @A & git push", "A"),
                             ("git commit -m 'run: cd C:\\app first' && (cd @A && ls) && git push", "S"), ("(cd @A && ls)  # was: cd C:\\app\ngit push", "S"),
                             ("git commit -m 'Set-Location $env:TEMP first' && (cd @A && ls) && git push", "S"), ("git commit -m 'run cd /c/app first'\n(cd @A)\ngit push", None),
                             ("echo -d @'body.json' http://x && (cd @A && ls) && git push", "S"), ('echo -F file=@"a b.png" http://x\n(cd @A && ls)\ngit push', "S"),
                             ("git log @'{u}'.. ; (cd @A && ls); git push", "S"), ("echo -d @'b.json' u; cd @A | cat; git push", "S"),
                             ("git commit -m 'run; cd \"$(pwd)' && echo 'x; $v = 1' && (cd @A && ls) && git push", "S"), ('echo "$env:USERNAME"; echo $(1); (cd @A); git push', "A"),
                             ('echo "it\'s done"\n(cd @A)\ngit push', None), (f"cd {b.name} & git push", None), (".\\zz && git push", None)):
            self.assertIn(self.ask(line.replace("@A", a.as_posix()), "run_command"), (folder and self.base / folder, None), line)
        for line, folder in (("F=@A; cd $F && echo hi & wait; git push", "S"), ("cd @A && ls >/dev/null &\ncd @B && git push", "B"), ("(cd @A && ls) & cd @B; git push", "B"), ("{ cd @A && ls; } & git push", "S")):
            self.assertEqual(self.ask(line.replace("@A", a.as_posix()).replace("@B", b.as_posix()), "Bash"), self.base / folder, line)
        self.assertEqual(self.ask(f"git commit -m @'\nfix\n'@\n(cd {a.as_posix()})\ngit push", "run_command"), a)  # only PowerShell has this text
        for message in ("-m \"$(cat <<'EOF'\nfix: it reads $env:TEMP\nEOF\n)\"", '-m "fix: read $env:TEMP"', "-m \"$(cat <<'EOF'\nfix \"$env:PATH\" lookup\nEOF\n)\""):
            self.assertEqual(self.ask(f"(cd {a.as_posix()} && ls >/dev/null) && git commit {message} && git push", "run_command"), self.base / "S", message)
            self.assertEqual(self.ask(f"cd /c/Windows && git commit {message} && git push", "run_command"), Path("C:/Windows"), message)
        self.assertIn(self.ask(f"git commit -m \"$(cat <<'EOF'\nuse @'\nx\n'@\nEOF\n)\" && (cd {a.as_posix()} && ls) && git push", "run_command"), (self.base / "S", None))
        self.assertIn(self.ask(f"git commit -m \"use @'\nx\n'@\" && (cd {a.as_posix()} && ls) && git push", "run_command"), (self.base / "S", None))
        self.assertIn(self.ask(f"echo done; (cd {a}); git push", "run_command"), (a, None))
        self.assertEqual(self.ask(f"F=1\n(cd {a.as_posix()} && ls)\ngit push", "run_command"), self.base / "S")
        start = time.monotonic()
        for big in ('\\"' * 50000, "`'" * 50000, "$'" * 50000, "^\"" * 50000, "(" * 90000):  # quotes that never end
            self.ask(big + "\ngit push", "run_command")
        self.assertLess(time.monotonic() - start, 12)
        for line, folder in (("call zzbuild & git push", None), (".\\zzbuild & git push", None), ('call "x y\\b.cmd" & git push', None), ("call npm ci & git push", self.base / "S"),
                             ("call git add -A & git push", self.base / "S"), ("call venv\\Scripts\\activate & git push", self.base / "S"), (".\\zz.exe & git push", self.base / "S"),
                             ("call start.bat & git push", None), ("call make & git push", None), (".\\zz x & git push", None), (".\\move & git push", None), ("cd..& git push", None)):
            self.assertEqual(self.ask(line, "run_command"), folder, line)
        for bash in ("cd /d/projects/app && git push", "cd /d && git push"):  # drive D in Git Bash, not cmd's switch
            self.assertIsNone(walk._CMD.search(bash))

    def test_odd_input_is_quick_and_quiet(self):
        """The hook runs on every shell call."""
        twice = "F0='cd .'; " + "".join(f'F{k}=\'eval "$F{k - 1}"; eval "$F{k - 1}"\'; ' for k in range(1, 18)) + 'eval "$F17"; git push'
        for command in ("git push '", "git push \"$(", "$(" * 5000 + "git push", "(" * 5000 + "git push", "{ " * 5000 + "git push",
                        'F="$F$F$F$F"; ' * 2000 + 'cd "$F" && git push', "git push " + "<< x | " * 7000, "a1=1;" * 20000 + "git push",
                        "git push\n" + "std::cout << value << std::endl;\n" * 3000, "if true; then " * 3000 + "git push", "`" * 9999 + "git push",
                        twice, "git push " + "<<<a " * 28_800, "git push; " + "$a[" * 24_000, "git push\n" + "{}\n" * 48_000,
                        "".join(f"v{k}=1; " for k in range(3600)) + "x && y; " * 4000 + "git push",
                        "bash -c \"" * 200 + "git push", "x" * 400_000 + "; git push", "a=1 " * 72_000 + "git push",
                        "".join(f"v{k}=1; " for k in range(3000)) + "case x in " + "a) x;; " * 8000 + "esac; git push",
                        "f0() { :; }; " + "".join(f"f{k}() {{ f{k - 1}; f{k - 1}; }}; " for k in range(1, 22)) + "f21; git push", "cd \\", "$", "@'", "", "\0", ")" * 3000, "<<", "case x in"):
            for tool in ("Bash", "PowerShell", ""):
                started = time.perf_counter()
                walk.act_folder(command, self.base / "S", walk.PUSH, tool)
                self.assertLess(time.perf_counter() - started, 2.5, command[:40])


if __name__ == "__main__":
    unittest.main()
