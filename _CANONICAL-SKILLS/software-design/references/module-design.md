# Module design

Use when designing or reshaping a module's interface, deciding where a seam
goes, making code testable through its interface, or when another skill
(`improve-codebase-architecture`, `test-driven-development`) needs the
deep-module vocabulary.

## Vocabulary (use these words exactly)

- **Module**: anything with an interface and an implementation, at any scale
  (function, class, package, slice across tiers). Avoid: unit, component,
  service.
- **Interface**: everything a caller must know to use it correctly: types, but
  also invariants, ordering, error modes, required configuration and
  performance characteristics. Avoid: API, signature (too narrow).
- **Implementation**: the code inside. Distinct from **adapter**, which names a
  role at a seam.
- **Depth**: behaviour a caller or test can exercise per unit of interface it
  must learn. Deep = much behaviour behind a small interface; shallow = the
  interface is nearly as complex as the implementation.
- **Seam**: a place where behaviour can change without editing in that place;
  where an interface lives. Choosing the seam is its own decision. Avoid:
  boundary (collides with DDD's bounded context).
- **Adapter**: a concrete thing that satisfies an interface at a seam.
- **Leverage**: what callers gain from depth; one implementation pays back across
  N call sites and M tests.
- **Locality**: what maintainers gain; change, bugs and verification concentrate
  in one place.

Rejected framings: depth as a ratio of implementation lines to interface lines
(rewards padding); "interface" as only a language `interface` keyword or public
method list.

## Principles

- Depth is a property of the interface. A deep module may be built from small
  internal parts with **internal seams** used by its own tests; those stay out of
  the external interface.
- **Deletion test**: imagine deleting the module. Complexity vanishes = it was a
  pass-through. Complexity reappears across callers = it earns its keep.
- **The interface is the test surface.** Callers and tests cross the same seam.
  Needing to test past the interface means the module has the wrong shape.
- **One adapter is a hypothetical seam; two adapters make it real.** Introduce a
  port only when something actually varies across it (typically production and
  test).
- When shaping an interface ask: fewer entry points? simpler parameters? more
  hidden inside?

## Designing for testability

1. Accept dependencies; do not construct them inside (`processOrder(order,
   gateway)`, not `new Gateway()` in the body).
2. Return results rather than mutating inputs (`calculateDiscount(cart)` returns
   a value; `applyDiscount(cart)` mutating the cart is harder to test).
3. Keep the surface small: fewer methods mean fewer tests, fewer parameters mean
   simpler setup.

## Deepening a cluster

Classify each dependency first; the category decides how the deepened module is
tested.

| Category | Example | Approach |
|---|---|---|
| In-process | pure computation, in-memory state | Merge and test through the new interface; no adapter |
| Local-substitutable | database with a local stand-in, in-memory filesystem | Run the stand-in in tests; the seam stays internal |
| Remote but owned | your own service over the network | Define a port; production adapter (HTTP, queue) plus in-memory test adapter |
| True external | third-party payment or messaging API | Inject a port; tests use a mock adapter |

Testing after deepening: replace, do not layer. Write tests at the deepened
interface, delete the old unit tests on the absorbed shallow modules, assert on
observable outcomes, and expect tests to survive internal refactors. A test
that changes whenever the implementation changes is testing past the interface.

## Design it twice

The first interface idea is rarely the best. For a chosen candidate:

1. Write the problem space for the user: constraints, dependencies and their
   categories, and a rough illustrative sketch (not a proposal).
2. Produce at least three radically different interfaces, each under one
   constraint: minimal (1-3 entry points), maximally flexible, optimised for the
   most common caller, and (when cross-seam dependencies exist) ports and
   adapters. Use parallel fresh-context sub-agents only when the cold-start cost
   pays for itself (`agent-team`); otherwise sketch them inline. Give every
   designer both this vocabulary and the project glossary.
3. Each design states: interface (types, methods, invariants, ordering, error
   modes), a caller usage example, what hides behind the seam, dependency
   strategy and adapters, and where leverage is high or thin.
4. Present them one at a time, compare on depth, locality and seam placement,
   then recommend one (or a named hybrid) with the reason. Give a verdict, not a
   menu.

## Done when

The chosen interface lists its invariants and error modes, every seam has two
real adapters or is removed, and the test plan targets the interface only.

Adapted from mattpocock/skills `codebase-design` (MIT).
