# Browser CLI fallback

Use an already available native browser tool first. Otherwise the bundle
installs Microsoft's `playwright-cli` (pin in `CATALOG.json`) without an MCP registration.
It is an alternative for agents with shell access, not a replacement for
Playwright MCP's interactive tool interface.

Set `NO_UPDATE_NOTIFIER=1` for this process and run `playwright-cli --help`.
Use a unique task session; the default profile is non-persistent. Never attach
to or load a personal authenticated browser profile without authorization.

```text
playwright-cli -s=my-task open https://example.com
playwright-cli -s=my-task eval "document.title" --raw
playwright-cli -s=my-task snapshot
playwright-cli -s=my-task close
```

Snapshots return a file link. Read/search only the portion needed, then use
the observed refs for click/fill. Reacquire refs after navigation. Screenshots
are useful for visual QA; DOM success alone does not prove presentation.
Use `<command> --help` for argument details. Never invent a selector/ref.

Close only your own named session, never `close-all` or `kill-all`. Do not run
`install --skills`: canonical skills and the bundle installer remain the
provider directory writers. Browser downloads are separate and optional;
check for an installed supported browser before fetching another. A PC with Edge
and no Chrome needs `--browser=msedge`; `Chromium distribution 'chrome' is not
found` means that flag, not a Chrome download.

Canvas pages: `ctx.getImageData` reads a same-origin canvas in-page. Device pixel =
logical pixel x (`canvas.width / innerWidth`) for a full-window canvas. Freeze the
animation or scan a region before sampling: a position read one frame earlier
returns the wrong colour. Two captures with a pause between them prove an animation
is live; `eyeproof compare` reports what changed, `eyeproof look` a blank frame.

[Upstream documentation](https://github.com/microsoft/playwright-cli)
