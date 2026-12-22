# Root Cause Tracing

An error deep in the stack usually comes from a bad value made much earlier. Walk
back caller by caller until you find where the value was created, and fix it there.

- **Log before the dangerous call, not after it fails**, with the arguments, the
  working directory and `new Error().stack`. In tests use `console.error`; the
  project logger may be silenced.
- **An empty path is a value.** `path.resolve("")` is the current directory, so a
  `git init` or a delete meant for a temp folder lands in the source tree. An empty
  `cwd` for a child process is no safer: some Node versions ignore it, and Node 26 on
  Windows fails with a misleading `ENOENT` that names the program. The usual origin is
  a fixture read before `beforeEach` filled it; make it a getter that throws when it
  is read too early.
- After the fix at the source, add a guard at a lower level only where another caller
  can still send the bad value, or where the operation destroys data.

## Finding Which Test Causes Pollution

If something appears during tests but you don't know which test, run
`find-polluter.sh` in this directory from the project root:

```bash
bash <this folder>/find-polluter.sh '.git' 'src/**/*.test.ts'
TEST_CMD='npx vitest run' bash <this folder>/find-polluter.sh 'out.tmp' 'src/**/*.test.ts'
```

It runs the matching test files one by one (`npm test <file>` unless `TEST_CMD` is
set) and stops at the first that creates the path. Delete the leftover first: while
the path exists every test is skipped.
