#!/usr/bin/env python3
"""Usage limits of agent runtimes, for the Herdr App mod `agent-limits`.

  limits.py [--agents ID ...]       the configured agents' limits as JSON
  limits.py statusline -- CMD...    Claude Code statusLine wrapper: keeps this
                                    session's rate_limits, then runs CMD with
                                    the same input and prints its output

Settings: `[limits]` of the registry (registry.example.toml):
  agents = ["claude", "codex"]        order shown; default: these two; kimi also built in
  show = "used"                       or "left": what the percent means
  [limits.commands]
  other = ["/path/to/agent-limits"]     any other agent: a command printing
                                      {"windows": [{"name", "used", "resets_at"}]}

Output: {"now", "show", "agents": [{"id", "seen", "windows", "resets", "error"}]};
a window is {"name", "used" (percent), "resets_at" (epoch s), "reset"}. `reset`
true: the window renewed after the last reading, so `used` is unknown (null).
`resets`: null, or {"available", "expires_at"}: limit resets the account may
spend (Codex grants them), the earliest expiry first.
Standard library only.
"""
import argparse
import hashlib
import json
import math
import os
import select
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

HUB = Path(__file__).resolve().parent
REGISTRY = Path(os.environ.get("HERDR_AGENT_KIT_REGISTRY") or HUB / "local" / "registry.toml")
CACHE = Path(os.environ.get("HERDR_AGENT_KIT_CACHE") or Path.home() / ".cache" / "herdr-agent-kit")
CLAUDE = CACHE / "limits" / "claude"
# herdr-gsd-template keeps its own taps of the same statusLine input; read them too.
ORCH = Path(os.environ.get("ORCH_CACHE_DIR") or Path.home() / ".cache" / "herdr-orch")
CODEX = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions"
KIMI = Path(os.environ.get("KIMI_CODE_HOME") or Path.home() / ".kimi-code")
FRESH = 6 * 3600  # Claude taps older than this are ignored when newer ones exist


def span(minutes):
    """300 -> 5h, 10080 -> 7d."""
    if minutes and minutes % 1440 == 0:
        return f"{minutes // 1440}d"
    return f"{minutes // 60}h" if minutes and minutes % 60 == 0 else f"{minutes}m"


def window(name, used, resets_at):
    return {"name": name, "used": round(float(used), 1), "resets_at": int(resets_at) if resets_at else None}


# ---------------------------------------------------------------- claude

CLAUDE_NAMES = {"five_hour": "5h", "seven_day": "7d", "seven_day_opus": "7d opus",
                "seven_day_sonnet": "7d sonnet", "spend_limit": "$"}


def claude_taps():
    """(seen, rate_limits) of every recorded Claude session."""
    for p in [*CLAUDE.glob("*.json"), *(ORCH / "owner-sessions").glob("*.json"), ORCH / "claude-statusline.json"]:
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        seen = d.get("seen") or d.get("observed_at")
        if isinstance(d.get("rate_limits"), dict) and seen:
            yield int(seen), d["rate_limits"]


def claude(now):
    """An idle session keeps showing the limits it last saw, maybe from before a
    reset: per window the latest resets_at is the current one, and in one window
    usage only grows, so the highest used wins."""
    taps = list(claude_taps())
    if not taps:
        return None, "no data yet: wrap the Claude statusLine (concepts/herdr-app-mods.md)"
    newest = max(s for s, _ in taps)
    best = {}
    for seen, rl in taps:
        if newest - seen > FRESH:
            continue
        for key, w in rl.items():
            if isinstance(w, dict) and w.get("used_percentage") is not None:
                k = (w.get("resets_at") or 0, w["used_percentage"])
                if key not in best or k > best[key][0]:
                    best[key] = (k, w)
    order = list(CLAUDE_NAMES)
    keys = sorted(best, key=lambda k: order.index(k) if k in order else len(order))
    return {"seen": newest, "windows": [
        window(CLAUDE_NAMES.get(k, k), best[k][1]["used_percentage"], best[k][1].get("resets_at")) for k in keys]}, None


# ---------------------------------------------------------------- codex

def codex_rpc(timeout=10.0):
    """Live account limits from `codex app-server` (account/rateLimits/read)."""
    p = subprocess.Popen(["codex", "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"clientInfo": {"name": "herdr-agent-kit", "version": "1"}}},
                {"jsonrpc": "2.0", "method": "initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "account/rateLimits/read"}]
        p.stdin.write("".join(json.dumps(m) + "\n" for m in msgs).encode())
        p.stdin.flush()
        deadline, buf = time.time() + timeout, b""
        while time.time() < deadline:
            if not select.select([p.stdout], [], [], max(0.0, deadline - time.time()))[0]:
                break
            chunk = os.read(p.stdout.fileno(), 65536)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("id") == 2:
                    if "error" in o:
                        raise RuntimeError(o["error"].get("message", "rpc error"))
                    return codex_limits(o["result"])
        raise TimeoutError("codex app-server did not answer")
    finally:
        p.kill()
        p.wait()


def codex_limits(result):
    limits = (result.get("rateLimitsByLimitId") or {}).get("codex") or result.get("rateLimits") or {}
    windows = [limits.get(k) for k in ("primary", "secondary")]
    summary = result.get("rateLimitResetCredits") or {}
    credits = [credit for credit in summary.get("credits") or [] if credit.get("status") == "available"]
    available = summary.get("availableCount")
    return {"windows": [window(span(w.get("windowDurationMins")), w["usedPercent"], w.get("resetsAt"))
                        for w in windows if w and w.get("usedPercent") is not None],
            "resets": {"available": len(credits) if available is None else available,
                       "expires_at": min((c["expiresAt"] for c in credits if c.get("expiresAt")), default=None)}}


def codex_logs():
    """Fallback: the newest Codex quota snapshot across recent session logs."""
    files = []
    for path in CODEX.glob("*/*/*/rollout-*.jsonl"):
        try:
            files.append((path.stat().st_mtime, path))
        except FileNotFoundError:
            continue
    newest, windows = None, []
    for modified, path in sorted(files, reverse=True)[:20]:
        if newest is not None and modified < newest:
            break
        try:
            with path.open(encoding="utf-8", errors="replace") as log:
                lines = [line for line in log if '"rate_limits"' in line]
        except FileNotFoundError:
            continue
        for line in reversed(lines):
            try:
                event = json.loads(line)
            except ValueError:
                continue
            limits = (event.get("payload") or {}).get("rate_limits") or {}
            if limits.get("limit_id") not in (None, "codex"):
                continue
            wins = [w for w in (limits.get("primary"), limits.get("secondary"))
                    if w and w.get("used_percent") is not None]
            if not wins:
                continue
            try:
                seen = datetime.fromisoformat(event["timestamp"]).timestamp()
            except (KeyError, TypeError, ValueError):
                seen = modified
            if newest is None or seen > newest:
                newest = seen
                windows = [window(span(w.get("window_minutes")), w["used_percent"], w.get("resets_at"))
                           for w in wins]
            break
    return (int(newest) if newest is not None else None), windows


RPC_EVERY = 30  # s; one app-server start costs about a second


def codex(now):
    """The fresher of two readings: the session logs (written on every Codex turn
    here, read on every call) and the live account limits (cached RPC_EVERY s:
    they also see usage from other machines)."""
    cache = CACHE / "limits" / "codex-rpc.json"
    try:
        rpc = json.loads(cache.read_text())
    except (OSError, ValueError):
        rpc = None
    error = None
    if not rpc or now - rpc.get("seen", 0) >= RPC_EVERY:
        try:
            rpc = {"seen": now, **codex_rpc()}
            cache.parent.mkdir(parents=True, exist_ok=True)
            tmp = cache.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(rpc))
            tmp.replace(cache)
        except Exception as e:  # no binary, logged out, protocol change
            error = f"app-server: {e}"
    seen, wins = codex_logs()
    best = max([r for r in (rpc, {"seen": seen, "windows": wins}) if r and r.get("windows")],
               key=lambda r: r["seen"] or 0, default=None)
    if best and rpc:
        resets = rpc.get("resets")
        if resets and (resets.get("expires_at") or 0) <= now:
            resets = {**resets, "expires_at": None}
        best = {**best, "resets": resets}
    return (best, None) if best else (None, f"{error or 'app-server: no limits'}; no limits in session logs")


# ---------------------------------------------------------------- kimi

KIMI_EVERY = 90  # s; the UI can poll without making an API request each time
KIMI_NAMES = {"limit_5h": "5h", "limit_7d": "7d", "limit_month_total": "month"}
KIMI_BASES = {"https://api.kimi.com/coding/v1", "https://api.kimi.ai/coding/v1"}
KIMI_AUTH_HOSTS = {"https://auth.kimi.com", "https://auth.kimi.ai"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # never forward the bearer token to a redirect destination


def kimi_refresh():
    """Delegate refresh rotation, locking and credential writes to the installed CLI.

    Start only our own loopback server, use its authenticated quota endpoint,
    then shut it down. Never implement a second OAuth writer beside Kimi.
    """
    binary = shutil.which("kimi")
    if not binary:
        candidate = KIMI / "bin" / "kimi"
        if candidate.is_file():
            binary = str(candidate)
    if not binary:
        raise RuntimeError("Kimi CLI is required to renew OAuth authorization")
    env = {**os.environ, "KIMI_CODE_HOME": str(KIMI)}
    p = subprocess.Popen([binary, "web", "--no-open", "--host", "127.0.0.1", "--port", "0"],
                         cwd=KIMI, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # Ignore proxy settings and refuse redirects for the local server bearer.
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        deadline = time.monotonic() + 20
        origin = None
        while time.monotonic() < deadline:
            if p.poll() is not None:
                raise RuntimeError("Kimi web exited before OAuth renewal; requires a compatible Kimi Code CLI")
            for path in (KIMI / "server" / "instances").glob("*.json"):
                try:
                    info = json.loads(path.read_text())
                    port = info.get("port")
                    if (info.get("pid") != p.pid or info.get("host") != "127.0.0.1"
                            or not isinstance(port, int) or not 0 < port < 65536):
                        continue
                    candidate = f"http://127.0.0.1:{port}"
                    with opener.open(candidate + "/api/v1/healthz", timeout=0.5):
                        origin = candidate
                    break
                except (OSError, ValueError, urllib.error.URLError):
                    continue
            if origin:
                break
            time.sleep(0.1)
        if not origin:
            raise TimeoutError("Kimi OAuth renewal server did not become ready")
        token = (KIMI / "server.token").read_text().strip()
        if not token:
            raise RuntimeError("Kimi local server authorization is unavailable")
        req = urllib.request.Request(origin + "/api/v1/oauth/usage",
                                     headers={"Authorization": f"Bearer {token}"})
        try:
            with opener.open(req, timeout=20) as response:
                result = json.load(response)
        except urllib.error.HTTPError as e:
            e.close()
            raise RuntimeError(f"Kimi local OAuth renewal HTTP {e.code}") from None
        if result.get("code") != 0 or (result.get("data") or {}).get("kind") != "ok":
            raise RuntimeError("Kimi could not renew authorization or read quota; check connectivity or kimi /login")
    finally:
        if p.poll() is None:
            p.terminate()
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def kimi_request():
    """Read quota, asking the installed Kimi CLI to renew expiring OAuth credentials."""
    try:
        with (KIMI / "config.toml").open("rb") as f:
            provider = tomllib.load(f).get("providers", {}).get("managed:kimi-code", {})
        if not isinstance(provider, dict):
            raise ValueError()
    except (OSError, ValueError, AttributeError):
        raise ValueError("Kimi provider configuration is missing or invalid") from None
    configured_base = provider.get("base_url") or "https://api.kimi.com/coding/v1"
    if not isinstance(configured_base, str):
        raise ValueError("Kimi API endpoint must be a string")
    base = os.environ.get("KIMI_CODE_BASE_URL", configured_base).rstrip("/")
    if base not in KIMI_BASES:
        raise ValueError("Kimi quota requires an official Kimi Code API endpoint")

    def nonempty(value):
        return value.strip() if isinstance(value, str) else ""

    inline = nonempty(provider.get("api_key"))
    env_name = nonempty(provider.get("api_key_env"))
    modes = [name for name, present in (("api_key", bool(inline)),
             ("api_key_env", bool(env_name)), ("oauth", "oauth" in provider)) if present]
    if len(modes) > 1:
        raise ValueError(f"Kimi provider credential conflict: {', '.join(modes)} are mutually exclusive")
    oauth = provider.get("oauth", {})
    if not isinstance(oauth, dict):
        raise ValueError("Kimi OAuth configuration is invalid")
    path = None
    refreshed = False

    def read_credential():
        try:
            credential = json.loads(path.read_text())
            if not isinstance(credential, dict):
                raise ValueError()
            return credential
        except (OSError, ValueError):
            raise ValueError("Kimi OAuth credential unavailable; reauthorize with kimi /login") from None

    def expiring(credential):
        try:
            expiry = credential.get("expires_at")
            return bool(credential.get("refresh_token")) and (expiry is None or float(expiry) <= time.time() + 60)
        except (TypeError, ValueError):
            raise ValueError("invalid Kimi OAuth credential expiry") from None

    def renew(credential):
        nonlocal refreshed
        if expiring(credential) and not refreshed:
            refreshed = True  # at most one native helper per collection attempt
            try:
                kimi_refresh()
            except Exception:
                raise RuntimeError("Kimi OAuth renewal failed; check CLI connectivity or kimi /login") from None
            return read_credential()  # native CLI owns writes and the durable winner
        return credential

    if "oauth" in provider:
        key = nonempty(oauth.get("key"))
        name = key.removeprefix("oauth/")
        if not name or name.startswith(".") or "/" in name or "\\" in name:
            raise ValueError("invalid Kimi credential name")
        if oauth.get("storage", "file") != "file":
            raise ValueError("Kimi quota requires file-based OAuth credentials")
        # Match the native runtime's slot identity, but never switch credentials silently.
        has_override = any(k in os.environ for k in
                           ("KIMI_CODE_BASE_URL", "KIMI_CODE_OAUTH_HOST", "KIMI_OAUTH_HOST"))
        host = (os.environ.get("KIMI_CODE_OAUTH_HOST", os.environ.get("KIMI_OAUTH_HOST"))
                if has_override else oauth.get("oauth_host"))
        if host is None:
            host = "https://auth.kimi.com"
        if not isinstance(host, str) or (host := host.strip().rstrip("/")) not in KIMI_AUTH_HOSTS:
            raise ValueError("Kimi OAuth requires an official authorization host")
        expected = "oauth/kimi-code"
        if host != "https://auth.kimi.com" or base != "https://api.kimi.com/coding/v1":
            identity = json.dumps({"oauthHost": host, "baseUrl": base}, separators=(",", ":"), ensure_ascii=False)
            expected = "oauth/kimi-code-env-" + hashlib.sha256(identity.encode()).hexdigest()[:16]
        if key != expected:
            raise ValueError("Kimi OAuth configuration/environment mismatch; align KIMI_CODE_BASE_URL, "
                             "KIMI_CODE_OAUTH_HOST and KIMI_OAUTH_HOST with config.toml, then use kimi /login")
        path = KIMI / "credentials" / f"{name}.json"
        token = nonempty(renew(read_credential()).get("access_token"))
    elif base != configured_base.rstrip("/"):
        raise ValueError("Set the API-key endpoint in Kimi config.toml before using it with the collector")
    elif env_name:
        token = nonempty(os.environ.get(env_name))
        if not token:
            raise ValueError("Kimi api_key_env is not set or is empty in the collector environment")
    else:
        token = inline
    if not token:
        raise ValueError("Kimi is not logged in; run kimi login")
    opener = urllib.request.build_opener(NoRedirect())
    for attempt in range(2):  # one direct quota retry, only with a different durable OAuth token
        req = urllib.request.Request(base + "/usages", headers={
            "Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "herdr-agent-kit/1"})
        try:
            with opener.open(req, timeout=8) as response:
                payload = json.load(response)
            break
        except urllib.error.HTTPError as e:
            e.close()
            if e.code == 401 and path:
                if attempt == 0:
                    winner = renew(read_credential())
                    new_token = nonempty(winner.get("access_token"))
                    if new_token and new_token != token:
                        token = new_token
                        continue
                # The native usage route does not force renewal of a fresh rejected token.
                raise RuntimeError("Kimi quota HTTP 401; reauthorize with kimi /login") from None
            if e.code == 401:
                raise RuntimeError("Kimi quota HTTP 401; check the configured API key") from None
            raise RuntimeError(f"Kimi quota HTTP {e.code}") from None
        except (OSError, urllib.error.URLError):
            raise RuntimeError("Kimi quota connection failed; check connectivity") from None
        except Exception:
            raise RuntimeError("Kimi quota request or response is invalid") from None
    try:
        wins = []
        for key, name in KIMI_NAMES.items():
            item = payload.get("usages", {}).get(key)
            if not isinstance(item, dict) or item.get("used_ratio") is None:
                continue
            reset = item.get("reset_time")
            resets_at = datetime.fromisoformat(reset.replace("Z", "+00:00")).timestamp() if reset else None
            win = window(name, max(0, min(100, float(item["used_ratio"]) * 100)), resets_at)
            # month_code is the Code share of the same monthly pool, not another limit.
            code = payload.get("usages", {}).get("limit_month_code")
            if key == "limit_month_total" and isinstance(code, dict) and code.get("used_ratio") is not None:
                code_used = round(max(0, min(100, float(code["used_ratio"]) * 100)), 1)
                win["breakdown"] = [{"name": "Kimi Code", "used": code_used},
                                    {"name": "Other Kimi", "used": round(max(0, win["used"] - code_used), 1)}]
            wins.append(win)
    except Exception:
        raise ValueError("Kimi quota response is invalid") from None
    if not wins:
        raise ValueError("Kimi quota response has no usage windows")
    return wins


def kimi(now):
    """Cache both success and failure; keep last known readings if the API is unavailable."""
    path = CACHE / "limits" / "kimi.json"
    try:
        cached = json.loads(path.read_text())
    except (OSError, ValueError):
        cached = {}
    if now - cached.get("attempted", 0) >= KIMI_EVERY:
        try:
            cached = {"seen": now, "windows": kimi_request(), "error": None}
        except Exception as e:
            cached["error"] = f"Kimi quota: {e}"
        cached["attempted"] = now
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(cached))
        tmp.replace(path)
    return (cached if cached.get("windows") else None), cached.get("error")


# ---------------------------------------------------------------- any other agent

def command(argv, now):
    r = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    if r.returncode:
        return None, (r.stderr or r.stdout).strip()[-200:] or f"exit {r.returncode}"
    data = json.loads(r.stdout)
    return {"seen": data.get("seen", now), "resets": data.get("resets"),
            "windows": [window(w["name"], w["used"], w.get("resets_at")) for w in data.get("windows", [])]}, None


ANTIGRAVITY_EVERY = 60
FLOW_EVERY = 300


def _read_cache(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _write_cache(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload))
    tmp.replace(path)


def _antigravity_agy_rows(settings, now):
    path = CACHE / "limits" / "antigravity-agy.json"
    cached = _read_cache(path)
    if not cached.get("rows") or now - cached.get("attempted", 0) >= ANTIGRAVITY_EVERY:
        agy_bin = settings.get("agy_command") if isinstance(settings, dict) else None
        if isinstance(agy_bin, list) and agy_bin and all(isinstance(a, str) for a in agy_bin):
            argv = agy_bin
        else:
            found = shutil.which("agy") or str(Path.home() / ".local" / "bin" / "agy")
            argv = [found, "usage", "--json"]
        try:
            result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
            if result.returncode:
                raise RuntimeError(f"agy usage exited with status {result.returncode}")
            groups = json.loads(result.stdout).get("command", {}).get("data", {}).get("groups", [])
            rows = []
            order = {"5h": 0, "weekly": 1}
            for group in groups:
                gname = str(group.get("name") or "")
                label = "Gem" if "gemini" in gname.lower() else "3P"
                buckets = sorted(group.get("buckets", []), key=lambda b: order.get(b.get("window", ""), 99))
                wins = []
                for b in buckets:
                    frac = b.get("remaining_fraction")
                    if frac is None or isinstance(frac, bool) or not isinstance(frac, (int, float)) or not math.isfinite(frac):
                        continue
                    rem = max(0.0, min(100.0, float(frac) * 100.0))
                    win_name = "7d" if b.get("window") == "weekly" else (b.get("window") or b.get("id") or "quota")
                    reset = b.get("reset_time")
                    resets_at = None
                    if reset:
                        dt = datetime.fromisoformat(reset.replace("Z", "+00:00"))
                        if dt.tzinfo is not None:
                            resets_at = dt.timestamp()
                    wins.append(window(win_name, 100.0 - rem, resets_at))
                if wins:
                    rows.append({"label": label, "windows": wins})
            if not rows:
                raise ValueError("agy usage returned no quota groups")
            cached = {"seen": now, "rows": rows, "error": None}
        except Exception as e:
            cached["error"] = f"Antigravity quota: {e}"
        cached["attempted"] = now
        _write_cache(path, cached)
    return cached.get("rows") or [], cached.get("seen"), cached.get("error")


def _flow_credits(settings, now):
    argv = settings.get("flow_command") if isinstance(settings, dict) else None
    if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) for arg in argv):
        return {}
    path = CACHE / "limits" / "antigravity-flow.json"
    cached = _read_cache(path)
    source = hashlib.sha256(json.dumps(argv).encode()).hexdigest()
    if cached.get("source") != source:
        cached = {}
    want_budget = settings.get("flow_budget")
    if "attempted" not in cached or cached.get("budget") != want_budget or now - cached["attempted"] >= FLOW_EVERY:
        env = {**os.environ, "GFLOW_CLI_BROWSER_VISIBILITY": "headless", "GFLOW_CLI_HEADLESS": "true"}
        try:
            result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15, env=env)
            if result.returncode:
                raise RuntimeError(f"Flow credits command exited with status {result.returncode}")
            data = json.loads(result.stdout)
            credits_left = data.get("credits")
            sub_credits = data.get("subscription_credits")
            if credits_left is None and isinstance(data.get("profiles"), list):
                for prof in data["profiles"]:
                    if isinstance(prof, dict) and prof.get("credits") is not None:
                        credits_left = prof["credits"]
                        sub_credits = prof.get("subscription_credits")
                        break
            if credits_left is None or isinstance(credits_left, bool) or not isinstance(credits_left, (int, float)):
                raise ValueError("Flow credits command returned no credit balance")
            credits_left = int(round(float(credits_left)))
            cfg_budget = settings.get("flow_budget")
            raw_budget = sub_credits if isinstance(sub_credits, (int, float)) and not isinstance(sub_credits, bool) and sub_credits > 0 else cfg_budget
            spaced = f"{credits_left:,}".replace(",", " ")
            if isinstance(raw_budget, (int, float)) and not isinstance(raw_budget, bool) and raw_budget > 0:
                effective_budget = max(int(round(float(raw_budget))), credits_left, 1)
                used = max(0.0, min(100.0, (1.0 - credits_left / effective_budget) * 100.0))
                win = window("credits", used, None)
                win["detail"] = f"{spaced} / {effective_budget:,} credits left"
                row = {"label": "Flow", "windows": [win]}
            else:
                row = {"label": "Flow", "windows": [], "text": f"{spaced} credits", "detail": f"Flow balance: {spaced} credits"}
            cached = {"seen": now, "row": row, "error": None, "balance": spaced}
        except Exception as e:
            cached["error"] = f"Flow credits: {e}"
        cached["attempted"] = now
        cached["source"] = source
        cached["budget"] = want_budget
        _write_cache(path, cached)
    return cached


def _flow_images(argv, now):
    """Read active local generation windows independently of the browser profile."""
    if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) for arg in argv):
        return None, "Invalid Flow image command"
    path = CACHE / "limits" / "antigravity-images.json"
    cached = _read_cache(path)
    source = hashlib.sha256(json.dumps(argv).encode()).hexdigest()
    if cached.get("source") != source or now >= cached.get("refresh", 0):
        cached = {"source": source, "refresh": now + 60}
        try:
            result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                    timeout=5, check=True, env={**os.environ, "GFLOW_CLI_UPDATE_CHECK": "0"})
            windows = json.loads(result.stdout)["windows"]
            if not isinstance(windows, list):
                raise ValueError()
            pools = []
            for item in windows:
                name, count = item["pool"], item["images"]
                reset = datetime.fromisoformat(item["resets_at"])
                if not isinstance(name, str) or not name.strip() or type(count) is not int or count < 0 or reset.tzinfo is None:
                    raise ValueError()
                if reset.timestamp() > now:
                    pools.append({"name": name, "images": count, "reset": reset.timestamp()})
                    cached["refresh"] = min(cached["refresh"], reset.timestamp())
            cached["pools"] = pools
        except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError, OverflowError):
            cached["error"] = "Flow image usage unavailable"
        _write_cache(path, cached)
    return cached.get("pools"), cached.get("error")


def _antigravity_flow_row(settings, now):
    credits = _flow_credits(settings, now)
    row, seen, error = credits.get("row"), credits.get("seen"), credits.get("error")
    if not isinstance(settings, dict) or "flow_image_command" not in settings:
        return row, seen, error

    pools, image_error = _flow_images(settings["flow_image_command"], now)
    balance = credits.get("balance", "?")
    video = f"{balance} left" if row else "?"
    video_tip = "Video credits unavailable"
    if row:
        video_tip = row["windows"][0]["detail"] if row["windows"] else row["detail"]
        if error:
            video += "*"
            video_tip += " (last known balance)"
    images = f"{sum(p['images'] for p in pools)} used" if pools is not None else "?"
    detail = [video_tip, image_error or "Images used in active 24h windows (local gflow only, estimated resets)"]
    for pool in pools or []:
        reset = datetime.fromtimestamp(pool["reset"]).astimezone().strftime("%H:%M %Z")
        detail.append(f'{pool["name"]}: {pool["images"]} used, resets ~{reset}')
    # https://support.google.com/flow/answer/16729550
    detail.extend(["Daily caps (Free / Plus & Pro / Ultra)",
                   "NB3 1K: 20 / 150 / 600  ·  2K: unavailable / 75 / 300 (gflow combines both)",
                   "NB2.1 & 2 Lite: 400 / 1000 / 1000 shared"])
    row = {"label": "Flow", "windows": [], "text": f"Video {video} · Images {images} (24h)",
           "counts": [{"name": "video", "value": video}, {"name": "images 24h", "value": images}],
           "detail": "\n".join(detail)}
    return row, seen, "; ".join(e for e in (error, image_error) if e) or None


def antigravity(settings, now):
    argv = settings.get("command") if isinstance(settings, dict) else None
    if argv is not None:
        if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) for arg in argv):
            return None, "configure [limits.antigravity] command"
        try:
            result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None, "Antigravity quota command failed to run"
        if result.returncode:
            return None, f"Antigravity quota command exited with status {result.returncode}"
        try:
            windows = []
            for quota in json.loads(result.stdout)["quotas"]:
                model = quota["model"]
                remaining = quota["remaining_percent"]
                if not isinstance(model, str) or not model.strip() or isinstance(remaining, bool) \
                        or not isinstance(remaining, (int, float)) or not math.isfinite(remaining) or not 0 <= remaining <= 100:
                    raise ValueError()
                reset = quota.get("reset_at")
                if reset is not None:
                    reset = datetime.fromisoformat(reset)
                    if reset.tzinfo is None:
                        raise ValueError()
                    reset = reset.timestamp()
                windows.append(window(model, 100 - remaining, reset))
            if not windows:
                return None, "Antigravity quota command returned no model quotas"
        except (TypeError, ValueError, KeyError, AttributeError, OverflowError, OSError):
            return None, "Antigravity quota command returned invalid data"
        return {"seen": now, "windows": windows}, None

    rows, agy_seen, agy_err = _antigravity_agy_rows(settings or {}, now)
    flow_row, flow_seen, flow_err = _antigravity_flow_row(settings or {}, now)
    all_rows = list(rows)
    if flow_row:
        all_rows.append(flow_row)
    flat = [w for r in all_rows for w in r["windows"]]
    errors = [e for e in (agy_err, flow_err) if e]
    seen_vals = [s for s in (agy_seen, flow_seen) if s]
    if not all_rows:
        return None, "; ".join(errors) if errors else "configure [limits.antigravity]"
    return {"seen": max(seen_vals) if seen_vals else now, "windows": flat, "rows": all_rows}, ("; ".join(errors) if errors else None)


BUILTIN = {"claude": claude, "codex": codex, "kimi": kimi}


def config():
    if REGISTRY.exists():
        with REGISTRY.open("rb") as f:
            return tomllib.load(f).get("limits", {})
    return {}


def collect(now=None, agents_override=None):
    now = int(now or time.time())
    cfg = config()
    commands = cfg.get("commands", {})
    agents = []
    for aid in agents_override or cfg.get("agents", ["claude", "codex"]):
        try:
            if aid in commands:
                data, error = command(commands[aid], now)
            elif aid == "antigravity":
                data, error = antigravity(cfg.get("antigravity", {}), now)
            elif aid in BUILTIN:
                data, error = BUILTIN[aid](now)
            else:
                data, error = None, "no command in [limits.commands]"
        except Exception as e:  # one broken source must not hide the others
            data, error = None, str(e)[-200:]
        entry = {"id": aid, "seen": None, "windows": [], "resets": None, "error": error}
        if data:
            entry["seen"], entry["resets"] = data.get("seen"), data.get("resets")
            for w in data["windows"]:
                gone = bool(w["resets_at"] and w["resets_at"] <= now)
                entry["windows"].append({**w, "used": None if gone else w["used"], "reset": gone})
            if data.get("rows"):
                norm_rows = []
                for r in data["rows"]:
                    rw = []
                    for w in r.get("windows", []):
                        gone = bool(w["resets_at"] and w["resets_at"] <= now)
                        rw.append({**w, "used": None if gone else w["used"], "reset": gone})
                    nr = {"label": r.get("label", ""), "windows": rw}
                    if r.get("text"):
                        nr["text"] = r["text"]
                    if r.get("counts"):
                        nr["counts"] = r["counts"]
                    if r.get("detail"):
                        nr["detail"] = r["detail"]
                    norm_rows.append(nr)
                entry["rows"] = norm_rows
        agents.append(entry)
    return {"now": now, "show": cfg.get("show", "used"), "agents": agents}


def statusline(cmd):
    """Keep this session's rate_limits, then hand the same input to CMD."""
    raw = sys.stdin.buffer.read()
    try:
        data = json.loads(raw)
        if data.get("rate_limits"):
            CLAUDE.mkdir(parents=True, exist_ok=True)
            name = "".join(c for c in str(data.get("session_id") or "session") if c.isalnum() or c == "-")
            tmp = CLAUDE / f".{name}.{os.getpid()}.tmp"
            tmp.write_text(json.dumps({"seen": int(time.time()), "rate_limits": data["rate_limits"]}))
            tmp.replace(CLAUDE / f"{name}.json")
            for old in CLAUDE.glob("*.json"):  # sessions long gone
                if time.time() - old.stat().st_mtime > 8 * 86400:
                    old.unlink(missing_ok=True)
    except Exception:
        pass  # the status line itself must keep working
    if not cmd:
        return 0
    r = subprocess.run(cmd, input=raw, capture_output=True)
    sys.stdout.buffer.write(r.stdout)
    return r.returncode


def main(argv):
    if argv[:1] == ["statusline"]:
        rest = argv[1:]
        return statusline(rest[1:] if rest[:1] == ["--"] else rest)
    parser = argparse.ArgumentParser(description="Collect agent usage limits.")
    parser.add_argument("--agents", nargs="+", metavar="ID", help="override the configured agent list")
    args = parser.parse_args(argv)
    print(json.dumps(collect(agents_override=args.agents)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
