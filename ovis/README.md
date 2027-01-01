# Optional extensions for Ovis 0.5.19

English | [Русский](README.ru.md)

Use an official [Ovis](https://github.com/ovis-sh/ovis) source checkout. No fork account is required. These are source patches, so an installed binary needs a rebuild. The installer checks the exact tag commit and never changes a running service. Linux x64 was tested with Bun 1.5 and herdr-core 0.1.23.

| Part | What it does |
|---|---|
| `mod` (default) | Shows Herdr folders, favorites and grouped limits in the local driver's sidebar. Each feature requires its corresponding host mod. |
| `fix` | Recognizes the Agy launcher and handles queued Codex follow-ups. No Agent Kit mod is required. |
| `both` | Applies both independent patches in one operation. |

## Build

Run from this Kit's root in a disposable clean checkout of Ovis. The first installer call only checks. Use the same part for each command.

```sh
git clone --branch v0.5.19 --depth 1 https://github.com/ovis-sh/ovis.git ../ovis-kit
python3 ovis/install.py ../ovis-kit --part both
python3 ovis/install.py ../ovis-kit --part both --apply
cd ../ovis-kit
git diff --cached --check
bun install --frozen-lockfile --ignore-scripts
bun run typecheck
bun --bun vite build apps/web
bun scripts/build-server.ts linux-x64 ../ovis-kit-build
```

The patch is staged for review. For a clean revision stamp, commit it locally before building. Back up the current installation. Deploy `dist/` and the matching `ovis-server` together using your existing Ovis service procedure. Keep device settings and TLS files in place. A stock release update can replace these changes. Recheck compatibility before updating.

## Host settings

Install the [Herdr App mods](../concepts/herdr-app-mods.md) first for the sidebar. Set these variables on the Ovis host and restart Ovis.

- `OVIS_HERDR_APP_HOME` is the absolute Herdr App configuration directory visible to the host. Use a Linux mount path in WSL.
- `OVIS_HERDR_MACHINE` is the Herdr App machine key for this core. Leave it unset for unprefixed local spaces.
- `OVIS_AGENT_LIMITS_SCRIPT` is the absolute path of the trusted Kit `limits.py` used by agent-limits. It runs as the service user. The machine and script must match the mod source configuration.
- For the optional Chat fix, set `OVIS_CODEX_SEND_NOW_INTERRUPT=0` to avoid Escape during a working turn. Without it the host keeps its original behavior.

Open a space menu to add or remove a star. An agent menu changes the favorite for its entire space. The star in the sidebar footer filters the existing tree, keeping the parent folders visible. Tap again to restore the full tree. The folder path takes one line under the agent name, including in compact mode. A visible Kit caller in another space shares that line. Only long paths scroll back and forth. With reduced motion enabled, swipe the line horizontally to read it. Stars are shared with Herdr App and survive closing an agent. Edit folders in Herdr App.

Grouped limits sit above the sidebar buttons, independent of the agent list height. They stay visible on wide screens with a mouse. On phones, including landscape, tap the Limits heading to hide the section or the gauge beside the star to hide or show it. It starts visible. The browser remembers your choice across menu closes and reloads. The muted period and percentage stay together on the left. The smaller reset label aligns right and wraps on narrow screens. The browser supplies the locale, hour cycle and time zone. A 5 px gap separates the labels from the bar. Cached samples can appear during refresh. Watch-only and bridged clients do not get these controls.

With the [image usage command](../concepts/herdr-app-mods.md) configured, Flow shows remaining video credits and the image count used in active 24-hour windows. Tap the row for details by model. This is local activity. Generations on other clients can be missing.

A single identifiable queued message can be recalled and sent after its draft matches. An ambiguous draft stays untouched. Terminal confirmation relies on a new matching completed transcript item. An identical manual message can be indistinguishable. Check the terminal before retrying an unconfirmed message.

## Verification and rollback

Tested each patch and both together on the pinned checkout, including reverse application. Check a nested group, a favorite after refresh, a quota reset time, drawer visibility after reload and the normal layout without host mods. Before committing, undo the staged patch from the Kit root with `python3 ovis/install.py ../ovis-kit --part both --remove`. It refuses changed files. After committing, revert your local patch commit and rebuild. To undo deployment, restore the previous server and web assets together.

Ovis source excerpts are covered by [the Ovis MIT license](LICENSE.ovis).
