# Herdr App mods: space groups, favorites and agent limits

Three mods for the Herdr App sidebar. They are ordinary Herdr App mods (gpui-kit JavaScript in
`mods/<name>/` of the app home) and use the existing herdr-core API.

## 1. Space groups (`herdr-app/space-groups`)

The shipped `spaces` list with folders. It keeps every shipped behavior: avatars, worktrees under
their checkout, sections per machine, git branch and ahead/behind, the space menu.

| Action | Result |
|---|---|
| Folder button in the Spaces header | new group on the machine of the shown space |
| Drag a space onto a group | the space goes into the group, at the end |
| Drag a space onto a space in a group | it lands before or after that space, by the pointer's half |
| Drag a space onto an ungrouped space | the shipped reorder (`space.move`) |
| Drag a space below the last row | out of every group |
| Drag a group onto a group's middle / edge | it becomes a subgroup / moves before or after it |
| Drag a group onto a space or below the last row | into that space's group / to the top level |
| Click a group | fold or unfold (accordion) |
| Right-click a group | Rename, New subgroup, Ungroup (its spaces and subgroups go to its parent) |

A group row shows how many spaces it holds, subgroups included, and the most urgent agent
status inside: spinner (working), colored dot (blocked, done), hollow dot (only idle agents).
Groups belong to one machine; a drag never crosses machines. In the narrow rail a group is a
chevron row with its status (click folds it) and its spaces keep their numbers.

Groups are a view of this screen. They live in the app's shared state (`shared("space-groups")`),
never in the core document `herdr-app`. Space ids, names, folders and tabs stay as they are, so
tools that find a space by the live folders of its terminals (`tool_ask.py --space module`, the GSD
template's `[workers] space = "project"`) work the same with or without groups. A space that is
gone is dropped from its group once its machine's layout is readable again.

## 2. Agent limits (`herdr-app/agent-limits`, `limits.py`)

One row per agent: its icon, name and every usage window the runtime reports (5h, 7d, a month, a
spend cap), each a percent with a thin bar. The color follows usage: green, then the theme's
working color from 70%, blocked color from 90%. Each model uses one 20 px row.
Above each bar, a muted period and the percentage sit on the left. The smaller reset label
sits on the right with a 3 px gap above the bar. From 104 px it shows the weekday and local
time. From 128 px it adds the numeric date when the clock and weekday fit.
Hover at any width for the full reset label. Click the header to reload regional settings.
QuickJS has no Intl. The mod reads the host's short date order, separator and clock format
from Get-Culture on Windows or LC_TIME on POSIX. It caches the last successful reading
in `agent-limits-format.json` in the app home and retries failed queries on refresh.
With no saved settings it shows only the clock until the first successful reading.
An agent that has limit resets to spend (Codex grants them) shows their count next to its name.
Hover a window for used, left and the full reset time; hover the name for the data's age; click the header to refresh (it refreshes every 10 seconds).
Claude's limits come with its API answers, so they change when a session makes a request and the
tap writes them at once. Rows whose data is older than 3 hours are dimmed. In the narrow rail each
agent shows its icon, the tightest window's percent and bar. A window that renewed after the last reading
shows `new`: nothing proves its usage yet.

`limits.py` (standard library) collects the data where the kit lives; the mod runs it on that
herdr machine (`source.json`, written by the installer). Settings are `[limits]` in the registry:

| Key | Meaning |
|---|---|
| `agents` | which agents, in order; default `["claude", "codex"]` |
| `show` | `used` (0% = nothing spent, default) or `left` (100% = all left) |
| `[limits.commands]` | any other agent (Cursor, ...): a command that prints `{"windows": [{"name", "used", "resets_at"}]}`, optionally `"resets": {"available", "expires_at"}` |

With one usage window, its bar spans the first two usage columns.

Antigravity is opt-in. With `[limits] agents = ["codex", "antigravity"]` and no custom `command`,
`limits.py` runs `agy usage --json` (cached for 60 s) and renders a single Antigravity block with
grouped sub-rows (`Gem` for Gemini 5h/7d, `3P` for Claude/GPT 5h/7d). To add Flow, use the same profile for both commands.
The first reads video credits headlessly every 300 seconds. The second reads the local gflow
catalog every minute and at a quota reset.

```toml
[limits]
agents = ["codex", "antigravity"]

[limits.antigravity]
flow_command = ["/absolute/path/to/gflow", "credits", "user", "--profile", "default", "--json"]
flow_image_command = ["/absolute/path/to/gflow", "data", "usage", "--profile", "default", "--json"]
```

Flow shows video credits left and images used across active 24-hour model windows.
Hover over the counts for usage and estimated resets by pool and
[Google's daily caps by plan](https://support.google.com/flow/answer/16729550).
Local counts miss generations in the browser and on other machines. gflow combines Nano Banana 3
1K and 2K even though each has a separate quota. A star marks a cached balance after a failed
refresh. A question mark means unavailable. Omit `flow_image_command` to keep the original
balance or the credits bar with `flow_budget`.

A custom `[limits.antigravity] command = [...]` override is still supported (10 s timeout, printing
`{"quotas":[{"model":"Example","remaining_percent":70,"reset_at":"2026-12-01T12:00:00Z"}]}`).
The generic `[limits.commands]` override also accepts the kit's standard window format.

Built-in sources:

| Agent | Source |
|---|---|
| Claude Code | `rate_limits` of the statusLine input. `limits.py statusline -- <old command>` wraps the statusLine, keeps one snapshot per session and runs the old command with the same input, so the visible line is unchanged. An idle session keeps showing what it saw last, maybe before a reset, so per window the latest `resets_at` wins and, within it, the highest usage. Snapshots of the GSD template's own tap are read too. |
| Codex | the fresher of the newest `rate_limits` in `~/.codex/sessions` logs (written on every Codex turn, read on every refresh) and `codex app-server` `account/rateLimits/read` (also sees other machines and the available limit resets from `rateLimitResetCredits.availableCount`; asked at most every 30 s, one start costs about a second) |
| Kimi Code | `GET /usages` on the configured official Kimi Code endpoint. Shows the available 5h, 7d and monthly total windows; missing windows are omitted. `limit_month_code` is the Code share of the same monthly pool, shown in the `month` tooltip rather than as a separate limit. Once the window has renewed, its old breakdown is hidden until a new reading. Successes and errors are cached for 90 s. On failure, the last successful reading keeps its original timestamp and quota windows alongside the error. Requests are limited to official API and OAuth hosts and reject redirects. API keys stay bound to the endpoint in the provider configuration. |

For Codex + Kimi, set `[limits] agents = ["codex", "kimi"]`; no Claude statusLine changes are needed.
Kimi provider settings come from `config.toml` in `~/.kimi-code` (or `KIMI_CODE_HOME`). Choose one authorization mode: `oauth`, a non-empty `api_key`, or `api_key_env` naming an environment variable. Conflicting modes are rejected. String values are trimmed. The named variable must be non-empty and visible to the collector process, including when it runs on another machine; an unset or empty variable reports a configuration error. API-key modes never start OAuth renewal.

For OAuth, the collector verifies that the configured credential slot matches the effective official API endpoint and OAuth host, then reads the CLI's existing credential. Mismatches, including incompatible `KIMI_CODE_BASE_URL`, `KIMI_CODE_OAUTH_HOST` or `KIMI_OAUTH_HOST` overrides, fail before credentials are read or requests are sent. Align the collector environment with `config.toml` and log in through Kimi; the collector never chooses another slot silently. Only file-based OAuth storage is supported. A token expiring within 60 s (or without an expiry) and with a refresh token triggers native renewal. This requires a compatible Kimi Code CLI on PATH or under `KIMI_CODE_HOME/bin` (the local API and instance registry were checked with 2.5.0). The collector briefly starts its own authenticated `kimi web --no-open` server on a loopback-only ephemeral port and calls its usage API. Kimi owns refresh locking, token rotation and atomic credential writes; the collector re-reads the durable winner, then stops its server. No browser, agent session or model request is started. Credential values never enter the kit cache or error messages.

After OAuth HTTP 401, the collector re-reads the durable credential to adopt a concurrent CLI rotation. If that winner needs ordinary renewal, it may invoke the native helper once. A different access token allows one final quota request. The compatible CLI's usage API does **not** expose forced renewal of a formally fresh token: an unchanged rejected token, or another 401, reports that reauthorization through `kimi /login` is needed. There are at most two direct quota requests and one native helper per collection attempt; the helper can make its own quota request. API-key 401 reports an API-key error. Other HTTP and connection errors do not trigger recovery or retries. Failures are retried after the 90 s cache interval.

## 3. Install

```sh
herdr-app/install.py --dry-run --claude-statusline   # what it would change
herdr-app/install.py --claude-statusline

# Codex only, using an override in source.json
python3 herdr-app/install.py --dry-run --agents codex
python3 herdr-app/install.py --agents codex
```

The installer copies all three mods, writes `source.json`, and in each of the person's layouts that has
the shipped sidebar points the `spaces` block at `space-groups` and adds an `agent-limits` block
under the agents list. Herdr's own layouts are read-only; when only `main` exists it writes a copy
`kit`. `--claude-statusline` wraps the global statusLine of `~/.claude/settings.json` once (backup:
`settings.json.pre-agent-limits`). Rerun it after an app update or a change of `[limits] agents`.
`--agents` sets the collector command and panel height for this installation. The registry's agent list still applies when the flag is omitted.
Restore the original `spaces` and `agents` blocks from your layout backup, remove the `agent-limits` block and delete the three mod folders to uninstall. If the installer created a separate Kit layout, switch back to your original layout first.

The GSD template's installer regenerates its `gsd-mission-control` layout from `main` and keeps
blocks other installers changed or added to the sidebar, so both can be installed in either order.

## Create a space in a folder and recover Bash directories

Right-click a group and choose **New space here…**. The plus button also opens the native
folder picker for local spaces and the Windows app's built-in WSL machine. For WSL the mod
runs wslpath and checks the directory on the destination. Cancellation creates nothing.
Other remote machines keep their standard plus action. Only a newly observed space on the
same machine with the selected folder can join the group.

A kept terminal can reopen at home after a restart. The sidebar follows its current
directory, which may differ from the space's original folder. For interactive Bash, copy
`herdr-app/remember-cwd.bash` to a trusted location and source it at the end of your Bash
startup file. The top-level shell records its last non-home directory at each prompt
under `~/.local/state/herdr-cwd/`, keyed by terminal ID and creation time. It restores only
when starting at home. A missing Windows drive gets up to ten seconds to mount. Failure preserves the record. To forget a path, remove its
record after closing the terminal. To disable recovery, remove the source line.
New terminal IDs, agent sessions and other shells are outside its scope.

Run `node tests/space-picker.mjs` and `bash tests/remember-cwd.sh` from the repository root.

## Favorite spaces

Right-click a space and choose **Add to favorites** or **Remove from favorites**. The star in the Spaces header filters the existing tree and keeps the parent folders visible. Click again to return to the full tree. Agents shows the full group path below each title, including pinned and nested agents.
For example, `Work / Alpha / common` stays distinct from `Work / Beta / common` when groups fold.
The path and any known Kit caller in another space share one line. When the line is too wide,
it scrolls back and forth. Hover to read both paths in the tooltip. Children without a space inherit the parent's path. A small star marks favorites. The machine name appears when agents span multiple machines. Pinning is independent.

Herdr App and Ovis share `space-favorites.json` in the Herdr App home directory. It stores space IDs including the machine prefix where applicable. Closing an agent leaves the space starred. On upgrade, star the spaces you want to keep. The old `kit.favorite` terminal labels are ignored.

The installer replaces the standard Agents block in personal layouts, including the newer `sheet-side` variant, and preserves custom agent panels. Back up your layout before installation. The derived `agents` and `spaces` mods retain the Herdr notices and [Apache license](../herdr-app/LICENSE.Apache-2.0). See [Ovis extensions](../ovis/README.md) for mobile access.
