# Calls through herdr

English | [Русский](herdr-calls.ru.md)

One protocol serves every worker, whatever runtime the caller and the worker use. The caller needs
only a shell; the worker is an interactive agent in a herdr-core terminal.

## Worker terminal

| Item | Rule |
|---|---|
| Name | `tool-<module>` (MCP), `tool-<module>-<profile>` (service) |
| Start | on the first call, in the module folder, with `env` carrying `PATH`, locale and proxies (herdr-core starts programs with its own environment), without a parent (`--no-parent`), so it outlives the caller; flags and start checks: [herdr-launch.md](herdr-launch.md) |
| Lifetime | one request at a time (exit code 3 if busy). Kit closes the worker after the final turn |
| Visibility | always shown in Herdr App. `space = "caller"` (default): the space of the calling terminal. `space = "module"`: the space whose tabs work inside the module folder now; created when none exists. Registry key `space`, flag `--space` |
| Reset | the configured reset runs before a new conversation. A retained follow-up skips the reset |

Herdr App keeps its layout in the herdr-core document `herdr-app` (spaces, tabs, terminals). A
terminal labelled `herdr.space=<id>` gets a tab in that space. A space is matched by the live
working folder of its terminals, since its stored `folder` is the folder it was created in. A new
space is added with `doc.set` and a version check.

For `space = "module"`, Kit prefers the exact live directory, then a live subdirectory,
then the stored folder. To distinguish MCP workers, set a unique `worker_name` of 1 to 32
ASCII letters, digits, dots, underscores or hyphens. Service names still use the profile.

Inside Herdr, Kit sends `/new` and `/clear` without the caller prefix so the runtime can
recognize them. The request keeps its caller information. A failed reset stops dispatch.
Omit `reset` for the runtime default. Set `reset = ""` on a module or service profile only
if reusing the previous conversation is acceptable.

On restore a worker tab may contain only a shell. After checking the module label, launch
directory, previous turn and live foreground, the kit leaves the shell untouched and uses one
stable alternate name. A restored shell can be in the project or home directory. Reused agents
must still be in the registered project. Unverified tabs require manual inspection.
Calls with a pending dialog or a busy worker never start a substitute.

Set `function_profiles = { review = "writer" }` in a local service module to select the first
profile for one function. Explicit `--profile` takes precedence. The service manifest and
write permissions stay unchanged. Sync refreshes cards after a registry edit.

## Closing a worker

For a series of revisions, use `--keep-open` on each intermediate `ask` or `call`. The next call
from the same terminal (same parent process outside Herdr), module and profile continues the
conversation. Each request needs its own write approval. Omit the flag on the final call.
If the series ends early, check `status <module>` then run `stop <module>` for your idle worker.
Pass the same `--profile <name>` to both commands for a service.

Kit checks the terminal address, module, request and completed turn before removing a worker.
A saved failure also ends the call. For async work, the watcher, `wait` or `result` performs
cleanup. Without a watcher, collect the result yourself. If cleanup is deferred, check again
after the turn ends. Leave busy, blocked and unverified tabs alone. Workers opened with `start`
or predating automatic cleanup remain under manual control.

## Request

The request carries the worker rules (scope, write mode, no secrets, no waiting for a person), the
task, the answer file path and, for a service, the directory for files meant for the caller. Rules
travel with the request, so every runtime gets them the same way. The answer file ends with exactly
`DONE` or `FAILED: <why>`; `FAILED: needs: <question>` is a question for the person.

## Completion

The rules follow herdr-gsd-template: durable evidence first, terminal facts second.

1. The answer file marker (`DONE`, `FAILED`) is the only proof of completion.
2. A terminal status alone never ends a wait. The turn counter of the worker must have moved past the
   request; after that the file gets `HERDR_AGENT_KIT_GRACE` seconds (20), since status and file
   writes are not ordered.
3. A turn that ended without a marker is reported with the tail of the worker's screen: usually a
   question or an error the worker printed instead of writing the file.
4. `blocked` (a permission or question dialog) gives exit code 4: a person answers it in Herdr App or
   `hc attach <terminal>`, never the calling agent.

Synchronous calls wait in one blocking command. With `--async` the call prints a task id; then:

| Caller | Signal |
|---|---|
| any | one blocking `wait <module> <task>` (as a background command where the runtime allows), or `result <module> <task>` (0 ready, 3 still running); no polling loops |
| inside herdr | a watcher terminal `w-<module>-<task>`, a child of the caller, runs `wait`; herdr-core types a note into the caller when it ends (`hc wait --children any` waits for it) |

## Exit codes

| Code | Meaning | Caller action |
|---|---|---|
| 0 | answer ready, path on stdout | read the file |
| 1 | failed or timeout | read stderr and the file |
| 2 | usage or configuration | fix the call |
| 3 | worker busy, or task still running | retry later |
| 4 | needs a person | ask the person to answer in Herdr App |
| 5 | write refused | ask the person; `--write` only after approval |
| 6 | profile failed (service) | ask the person, then `--profile <name>` from stderr |

## Audit

Every request and result is a line in `~/.cache/herdr-agent-kit/audit.jsonl`; a service task keeps
`task.json`, `answer.md` and its files in `~/.cache/herdr-agent-kit/<module>/<task>/`.
