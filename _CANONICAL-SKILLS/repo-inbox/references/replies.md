# Reply examples

Load on demand. Short, concrete, maintainer's voice; replace the placeholders.
No AI attribution, no private names, no machine paths.

## Fixed

> Fixed in abc1234 and released in 1.4.2. The parser now skips empty lines
> instead of stopping there. Thanks for the clear report.

## Merged (first-time contributor)

> Merged, thanks, and welcome. This ships in the next release.

## Asking for a change

> Thanks for this. One change before it can go in: the new flag needs a test
> in `tests/test_cli.py` that covers the empty case. Everything else looks good.

## Cannot reproduce

> I can't reproduce this on 1.4.1 with a clean config. Which version are you
> on, and what are the exact steps and the full output?

## Declined

> Thanks for the idea. This is out of scope: the tool reads files and never
> uploads them, and a sync feature would change that. Closing for that reason.

## Deferred

> This fits the project, but it is larger than a quick change. It is recorded
> as an open item; what is missing is a design for the config format. I will
> update this issue when work starts.

## Bot pull request on a vendored path

> Closing: `vendor/` is a copy of an upstream project and is updated from there,
> not here. An ignore rule for that path is added in def5678.

## Security report in a public thread

> Thanks for reporting this. Please send the details through a private
> security advisory (Security tab, "Report a vulnerability") so they are not
> public before a fix ships. We will continue there.
