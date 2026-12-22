# Hermes Agent Tool Mapping

Skills speak in actions ("dispatch a subagent", "create a todo", "read a file"). On Hermes Agent these resolve to the tools below.

## Tools

| Action skills request | Hermes tool |
|---|---|
| Read a file | `read_file` |
| Create a new file | `write_file` |
| Edit a file (targeted patch) | `patch` |
| Run a shell command | `terminal` |
| Search file contents | `search_files` |
| Find files by name | `search_files` with `target="files"` |
| Fetch a URL / read a webpage | `web_extract(urls=[...])` |
| Search the web | `web_search(query=...)` |
| Dispatch a subagent | `delegate_task(tasks=[{"goal": ..., "context": ...}])` |
| Task tracking | `todo_list` tool |
| Invoke a skill | `skill_view("skill-name")` |

## Instructions file

When a skill mentions "your instructions file," on Hermes Agent this is **`AGENTS.md`** in the project directory, or **`SOUL.md`** globally in the Hermes home (`HERMES_HOME` when set, else `%LOCALAPPDATA%\hermes` on Windows, `~/.hermes` elsewhere).

## Invoking a skill

Hermes Agent has a `skills` toolset with `skill_view` and `skills_list` tools.
To invoke a superpowers skill, use:

```
skill_view("brainstorming")
skill_view("test-driven-development")
```

If `skill_view` cannot find a superpowers skill (it may not appear in the catalog
until the plugin fully registers it), fall back to reading the SKILL.md directly:

```
read_file(path="<Hermes home>/plugins/superpowers/skills/<skill-name>/SKILL.md")
```

This fallback is the same mechanism used by other harnesses without native skill loading.

## Subagent dispatch

Use `delegate_task` to spawn isolated subagents. One entry per subagent; entries
in one call run in parallel, up to `delegation.max_concurrent_children`:

```
delegate_task(tasks=[{"goal": "...", "context": "..."}])
```

- Each child sees only its own `context`, inherits the parent model unless
  `delegation.model` pins one, and top-level children run in the background.
- `output_schema` per task gets the answer as validated JSON; `images` per task
  passes files or URLs the child must see.
- Live control: `action="list" | "steer" | "stop" | "continue"` with
  `subagent_id` and `message`. Fix rounds resume a finished child with
  `action="continue"`.

If `delegate_task` is unavailable, do the work inline rather than inventing tool calls.

## Task tracking

Use the `todo_list` tool for task tracking within a session. For multi-agent task boards, use `hermes kanban` CLI if available. Treat older `TodoWrite` references as the task-tracking action.
