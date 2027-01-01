# Changelog

## 0.2.6 - 2027-01-01

- Keep the agent's folder path and any Kit caller on one line in Herdr App and the optional Ovis 0.5.19 sidebar mod. Only paths wider than the available space scroll back and forth.
- Keep the full paths in desktop tooltips. In Ovis, users who prefer reduced motion can scroll the line manually.

## 0.2.5 - 2027-01-01

- Keep the Ovis limits toggle available on touch screens wider than 768 px, including phones in landscape. Tap the Limits heading to hide the panel and the gauge to bring it back. Preserve the choice across rotation and reload.

## 0.2.4 - 2027-01-01

- Show the full folder path for agents in Herdr App and Ovis. Kit workers also show the caller's path when it is available in another space.
- Separate Flow video credits from local image usage in active 24-hour windows. Configure the optional image usage command to see counts by model. No subscription tier is assumed.
- Update the optional Ovis 0.5.19 mod patch. Tap the Flow row for details on phones. The independent Chat patch is unchanged.

## 0.2.3 - 2027-01-01

- Document a maintainer service for reproducible incidents from any project or empty directory. Keep report handling separate from publication and prevent recursive calls.

## 0.2.2 - 2026-12-31

- Keep grouped limits inside the Ovis sidebar above the footer buttons. Resizing the agent list leaves them in place.
- Show limits by default on phones. The gauge toggles the section and the browser remembers the choice across menu closes and reloads. Desktop limits stay visible.
- Update the optional mod patch for Ovis 0.5.19 and add a regression test for mobile and desktop layouts. The independent Chat patch is unchanged.

## 0.2.1 - 2026-12-31

- Keep the period and percentage together on the left, align the reset label on the right and add space above the bars in Herdr App and Ovis.
- Use the system date order, separator and clock in Herdr App. Reuse the last working format and retry on failure. Ovis follows the browser's locale and hour cycle.
- Update the optional Ovis mod patch for 0.5.19. The independent Chat patch is unchanged.

## 0.2.0 - 2026-12-31

- Support asynchronous MCP requests with `ask --async`, `wait` and `result`. Resume a timed-out request by ID without resending. Use a fresh ID for each new request.
- Retry an explicit Herdr startup rejection with bounded backoff. Keep uncertain deliveries and busy workers out of the retry path.

## 0.1.12 - 2026-12-31

- Show quota percentages on the left and periods and smaller reset timestamps on the right in Herdr App and Ovis. Match the Ovis limits popover to the sidebar width.

## 0.1.11 - 2026-12-31

- Restore left-aligned periods and percentages above Herdr quota bars. Align reset times to the right and include the date in wider cells. Keep the compact row height.

## 0.1.10 - 2026-12-31

- Filter the folder tree by favorite spaces in Herdr App and Ovis. Keep space names in Agents, shorten desktop quota rows and open mobile limits from the sidebar footer. Star spaces from their menus when upgrading from terminal favorites.

## 0.1.9 - 2026-12-31

- Share favorite agents and folder paths across Herdr App and Ovis. Add separate, reversible source patches for the Ovis 0.5.19 sidebar and Agy/Codex Chat fixes, with installation guides in English and Russian.

## 0.1.8 - 2026-12-31

- Center Agent Limits values and show the reset weekday and time under each bar, including resets today and beyond six days. Keep the date in normal-width cells and in the tooltip.

## 0.1.7 - 2026-12-30

- Leave restored shell tabs untouched. Use one verified replacement worker, check its project and runtime, and prefer the exact live folder for module spaces.
- Support optional MCP worker names and per-function service profiles. Explicit `--profile` wins. Service cards reflect local profile changes.
- Send `/new` and `/clear` as bare commands inside Herdr. Allow `reset = ""` and stop dispatch if a reset fails. Clarify write approval for MCP file changes.
- Separate first installation from upgrades in the Ovis guide. Verify the server and web build together and document rollback and LAN pairing.

## 0.1.6 - 2026-12-30

- Close owned one-shot workers after collecting their final reports. Use --keep-open between revisions and omit it on the last request.
- Update the Ovis installation and upgrade guide for 0.5.19 and herdr-core 0.1.23. Restore the executable mode of the self-check.
- Restore kept Bash directories, support grouped space folders and show grouped limits and Flow credits.

## 0.1.5 - 2026-12-01

- Document how to prepare upstream fixes and verify publication authorization.
- Use Codex's account reset count and the actual timestamp of session quota snapshots.
- Allow a single quota bar to span two columns and add an opt-in Antigravity quota adapter.
- Allow the Herdr App installer to select agents without editing the registry.
- Reject requests to worker terminals that have returned to a shell.
- Update the test workflow to checkout and setup-python v7.

## 0.1.4 - 2026-11-24

- Document Ovis access to existing Herdr App sessions from Android over home Wi-Fi: WSL user
  service, private HTTPS, pairing and PWA installation after restarting Chrome. Cover the cloud
  relay and the Android VPN conflict with Tailscale.

## 0.1.3 - 2026-11-09

- `concepts/herdr-launch`: a Codex started by hand needs `features.daemon_auto_start = false`; the
  Codex profile must allow writes to the shared caches `~/.cache/herdr-agent-kit` and `~/.cache/herdr-orch`.

## 0.1.2 - 2026-11-09

- `concepts/herdr-launch`: the end of a turn shows as `done` or as `idle` in any runtime; the earlier
  note that Codex always ends with `done` was wrong (a Codex turn also ended with `idle`).

## 0.1.1 - 2026-11-09

- Codex workers start with `--no-daemon`; without it Codex runs commands outside the hc terminal.
- `hc` failing with `Operation not permitted` reports the cause: the caller's sandbox blocks local
  sockets (network off in its permission profile), not a stopped core.
- Workers get `HOME` with the other passed variables.
- `concepts/herdr-launch`: the command-channel check names the cause and the fix; the wait section is a
  completion protocol: the marker in the report file decides, `done` and `idle` both end a turn.

## 0.1.0 - 2026-11-09

First tagged release. Requires herdr-core (`hc`, checked with 0.1.16); the older `herdr` terminal
multiplexer is not supported.

- MCP registry: one machine registry of folders with MCP servers, tool cards generated by
  `tools/list` (`mcp_probe.py`), narrow calls through a visible worker (`tool_ask.py ask`).
- Service repositories: typed functions declared in `agent-service.toml`, profiles with runtime,
  model and effort, synchronous and `--async` calls (`tool_ask.py call`, `wait`, `result`).
- Calls through herdr-core: persistent worker terminals per module, reset before each request,
  rules in the request, answer file with `DONE` or `FAILED`, exit codes, audit log.
- Linked projects: `.agent-tools/` index and per-module files, pointer line in the project's
  `AGENTS.md`, kept current by `sync`.
- Herdr App mods: `space-groups` (groups and subgroups of spaces) and `agent-limits` (usage limits of
  Claude and Codex), installer `herdr-app/install.py`, collector `limits.py`.
- Documentation: `concepts/herdr-launch.md` describes how any agent session starts another agent
  in its own Herdr App tab under the calling terminal (space and tab, flags, start checks, the check
  of the agent's command channel, waiting, cleanup) without the kit's code; README states that only
  herdr-core is used.
