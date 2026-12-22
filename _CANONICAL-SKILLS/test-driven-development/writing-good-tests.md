# Writing Good Tests

Read when adding mocks, test helpers or an expectation you had to compute.

- **Name the break.** Which production change should make this test fail, and is that
  change a bug? If only a deliberate decision can fail it (a constant, exact wording,
  private structure), test the behavior that depends on the decision instead: not
  `expect(MAX_RETRIES).toBe(5)` but "the 6th attempt never happens".
- **Derive the expected value by hand.** A value built with the code under test, or
  its helpers, passes whatever that code does.
- **Run scripts and configs, do not grep them.** Assert output, side effects or exit
  codes against controlled input.
- **Your code, not the framework.** Test the route you register or the query you emit.
  When upstream behavior surprised you, pin it with one narrow test that names the
  assumption.
- **Mock at the slow or external edge only**, and list the real method's side effects
  first: a mock that swallows a write another step reads hides the bug.

  ```typescript
  // The mock swallows the config write that duplicate detection reads
  vi.mock('ToolCatalog', () => ({ discoverAndCacheTools: vi.fn().mockResolvedValue(undefined) }));
  // Better: mock only the slow server startup; the config write stays real
  vi.mock('MCPServerManager');
  ```

- **Mock the whole response shape**, every documented field. A partial mock passes
  while integration breaks on the field you left out.
- **Never assert on the mock itself.** Assert arguments, counts or order only when
  they are part of the contract.
- **Test-only cleanup lives in test helpers**, not as a method on the production class.
- When the mock setup outgrows the test, switch to an integration test with the real
  parts.

## Mutation check

Before finishing, break the code in your head, or for real in risky logic: wrong
constant, wrong branch, missing side effect, empty return, missing check for empty,
nil, unauthorized or malformed input. A mutation no test catches marks unprotected
behavior.
