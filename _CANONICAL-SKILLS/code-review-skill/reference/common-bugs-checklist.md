# Common Bugs Checklist

Traps that look correct on the page or depend on the installed version. Check the
version in the lock file first; look up anything newer than this list.

## Web

- **React 19:** `useFormStatus` reads the parent form, so it does nothing in the
  component that renders the `<form>`. `use()` with a promise created during render
  suspends again on every render.
- **TanStack Query v5:** `isLoading` means `isPending && isFetching`, so a disabled
  query with no data is `isPending` but not `isLoading`. `useSuspenseQuery` takes no
  `enabled` or `placeholderData`. Only the object call form exists.
- **Vue:** destructured props are reactive from 3.5 on and dead copies before it.
  Passing one to `watch` or a composable still needs a getter: `() => count`.
- **Svelte 5:** state read after an `await` inside `$effect` is not tracked;
  destructuring a `$state` object copies the values. A SvelteKit page with form
  actions cannot be prerendered.
- **Angular:** components are standalone by default from 19 and zoneless from 21.
  Without zone.js a plain field write does not refresh the view, reactive-form
  changes need `markForCheck()` or a signal, and `NgZone.onStable` never fires.
  Signal reads after an `await` in an `effect` are untracked. `takeUntilDestroyed()`
  needs an injection context or a `DestroyRef`.
- **NestJS:** nested DTOs are not validated without `@Type(() => Child)` beside
  `@ValidateNested()`. Injecting a request-scoped provider makes its consumer
  request-scoped too.
- **JavaScript:** `new Date("2026-01-05")` is UTC, `new Date("2026-01-05T00:00")` is
  local time. `forEach` does not wait for async callbacks.

## Python

- **FastAPI:** a blocking call in an `async def` route stops every request on that
  worker; a plain `def` route runs in a thread pool of 40 by default. A
  current-user dependency proves who is calling, not that the row is theirs. Tests
  that set `app.dependency_overrides` must clear it.
- **asyncio:** keep a reference to the result of `create_task`; the loop holds only a
  weak one and the task can disappear.
- **Django:** `update()`, `bulk_create()` and queryset `delete()` skip `save()` and
  `Model.delete()`; work meant for after the commit belongs in
  `transaction.on_commit`.

## JVM and .NET

- **Java:** `Stream.toList()` needs 16 and returns an unmodifiable list.
  `Collectors.toMap` throws on duplicate keys and on null values. `YYYY` in a date
  pattern is the week-based year. `supplyAsync` without an executor uses the common
  pool. Do not ask a Java 8 or Spring Boot 2 project for records or `jakarta.*`.
- **Spring:** `@Transactional`, `@Async` and `@Cacheable` do nothing when a bean calls
  its own method.
- **Kotlin:** catching `Exception` in a coroutine swallows `CancellationException`;
  rethrow it. `withContext` around `emit` inside `flow { }` fails at run time; use
  `flowOn`.
- **EF Core:** several collection `Include`s multiply rows; `AsSplitQuery` avoids it
  but the queries are not one consistent snapshot without a transaction.

## Systems languages

- **Rust:** in `tokio::select!`, `read` is cancel-safe and `read_exact` is not: a lost
  branch loses the bytes. A `std` mutex guard held across `.await` can deadlock. A
  safe function whose `unsafe` block is guarded only by `debug_assert!` is unsound in
  release builds.
- **Go:** loop variables are per iteration only when `go.mod` says `go 1.22` or later.
  A nil pointer stored in an interface is not `nil`.
- **C and C++:** the future from `std::async` blocks in its destructor. A
  `string_view` or `span` of a temporary dangles. Signed overflow is undefined, so a
  check written after the addition can be removed by the compiler.
- **Qt 5 to 6:** `QList` is now `QVector`, so references into it break when it grows.
  `QStringRef` became `QStringView`; `QMouseEvent::pos()` became `position()`.
- **Zig:** the standard library's I/O and containers change between 0.x releases;
  read the installed version's source, not memory.

## Ruby and PHP

- **Rails:** arrays of hashes in `params.expect` need double brackets:
  `comments: [[:text]]`. `update_all` and `delete_all` skip callbacks and
  counter caches. Reordering an integer enum changes the meaning of stored rows.
- **PHP:** dynamic properties are deprecated from 8.2. `in_array` compares loosely
  unless the third argument is `true`.

## SQL

- `NOT IN` with a NULL in the list returns no rows.
- A unique index allows several NULLs in PostgreSQL, MySQL and SQLite; PostgreSQL 15+
  has `NULLS NOT DISTINCT`.
- Check-then-insert races without a unique constraint behind it.
- Case and accent matching follow the collation, which can differ between the
  developer's machine and production.
