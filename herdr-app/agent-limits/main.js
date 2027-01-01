// Agent limits: how much of each agent runtime's usage windows is used
// (5 hours, 7 days, a month, a spend cap), one compact row per agent.
//
// Data: herdr-agent-kit's limits.py, run where the kit lives (`source.json`,
// written by the installer: { "on": machine or null, "argv": [...] }). Which
// agents are shown is the kit's `[limits]` setting, not this file.
// Hover a window for its reset in the system's date and time format; an
// agent with limit resets to spend (Codex grants them) shows their count.
// Click the header to refresh now.

import { View, div, svg, image } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { exec, readTextFile, writeTextFile, appHome, theme, shared, window } from "herdr";

const EVERY = 10000; // a tap is written on every agent turn; limits.py answers in ~50 ms
const STALE = 3 * 3600; // data older than this is dimmed
const NAMES = { claude: "Claude", codex: "Codex", opencode: "OpenCode", cursor: "Cursor", kimi: "Kimi", antigravity: "Antigravity", gemini: "Gemini" };

function span(sec) {
  const minutes = Math.max(1, Math.round(sec / 60));
  if (minutes < 60) return `${minutes}m`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h 0m`;
  return `${Math.floor(hours / 24)}d ${hours % 24}h`;
}

// QuickJS has no Intl. Keep the last working host format across reloads.
// On first launch show only the clock until the host reports its date order.
let FMT = null;

function validFormat(f) {
  return typeof f?.time === "string" && /[Hh]/.test(f.time) && /m/.test(f.time)
    && typeof f.date === "string" && f.date.includes("d") && f.date.includes("M")
    && Array.isArray(f.days) && f.days.length === 7 && f.days.every(d => typeof d === "string" && d.length);
}

async function systemFormat() {
  if (window().platform === "windows") {
    const ps = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $f=(Get-Culture).DateTimeFormat; "
      + "@{time=$f.ShortTimePattern; date=$f.ShortDatePattern; sep=$f.DateSeparator; clock=$f.TimeSeparator; "
      + "am=$f.AMDesignator; pm=$f.PMDesignator; days=$f.AbbreviatedDayNames} | ConvertTo-Json -Compress";
    const r = await exec("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", ps]);
    if (r.code !== 0) throw new Error("Get-Culture failed");
    return JSON.parse(r.stdout.trim());
  }
  const r = await exec("locale", ["-k", "LC_TIME"]);
  const k = Object.fromEntries([...r.stdout.matchAll(/^(\w+)="(.*)"\r?$/gm)].map((m) => [m[1], m[2]]));
  const [am, pm] = (k.am_pm ?? "AM;PM").split(";");
  return { time: /%[Irl]/.test(k.t_fmt ?? "") ? "h:mm tt" : "HH:mm",
    date: k.d_fmt.replace(/%[de]/g, "dd").replace(/%m/g, "MM"),
    am, pm, days: k.abday.split(";") };
}

function resetLabel(ts, width = Infinity) {
  const d = new Date(ts * 1000), h = d.getHours(), two = n => String(n).padStart(2, "0");
  if (!FMT) return `${two(h)}:${two(d.getMinutes())}`;
  const time = FMT.time.replace(/'([^']*)'|HH|H|hh|h|mm|tt|:/g, (m, quoted) =>
    quoted ?? { HH: two(h), H: String(h), hh: two(h % 12 || 12), h: String(h % 12 || 12),
      mm: two(d.getMinutes()), tt: h < 12 ? FMT.am : FMT.pm, ":": FMT.clock ?? ":" }[m]).trim();
  const month = two(d.getMonth() + 1), day = two(d.getDate());
  const sep = FMT.sep ?? FMT.date.match(/[.\/-]/)?.[0] ?? "/";
  const date = FMT.date.indexOf("M") < FMT.date.indexOf("d") ? month + sep + day : day + sep + month;
  const weekday = FMT.days[d.getDay()];
  return [weekday, width >= 128 + Math.max(0, weekday.length + time.length - 8) * 5 ? date : "", time]
    .filter(Boolean).join(" ");
}

// The program table's icon for an agent (as the + menu shows it), if Herdr knows the agent.
function icon(id) {
  for (const list of Object.values(shared("new-menu.agents") ?? {})) {
    const a = (list ?? []).find((x) => x.key === id);
    if (a?.icon) return a;
  }
  return null;
}

export default class AgentLimits extends View {
  init(_props, cx) {
    this.data = null;
    this.error = null;
    this.width = 300;
    cx.timer.every(EVERY, (cx) => this.refresh(cx));
    this.refresh(cx);
  }

  refreshFormat(cx) {
    if (this.readingFormat) return;
    this.readingFormat = true;
    this.hasFormat = false;
    cx.spawn(async (cx) => {
      const path = appHome() + "/agent-limits-format.json";
      let cached = null;
      try {
        cached = await readTextFile(path);
        const saved = JSON.parse(cached);
        if (!FMT && validFormat(saved)) { FMT = saved; cx.notify(); }
      } catch { /* A missing or damaged cache must not block the OS query. */ }
      try {
        const current = await systemFormat();
        if (!validFormat(current)) return;
        FMT = current;
        this.hasFormat = true;
        cx.notify();
        const text = JSON.stringify(current);
        if (text !== cached) await writeTextFile(path, text, cached);
      } catch { /* Keep the last good format and retry failed queries on refresh. */ }
      finally { this.readingFormat = false; }
    });
  }

  refresh(cx, manual = false) {
    if (manual || !this.hasFormat) this.refreshFormat(cx);
    if (this.busy) return;
    this.busy = true;
    cx.spawn(async (cx) => {
      try {
        const text = await readTextFile(`${appHome()}/mods/agent-limits/source.json`);
        if (!text) throw new Error("source.json is missing: run the kit's herdr-app installer");
        const src = JSON.parse(text);
        const r = await exec(src.argv[0], src.argv.slice(1), { on: src.on ?? null });
        if (r.code !== 0) throw new Error((r.stderr || r.stdout || `exit ${r.code}`).trim().slice(-200));
        this.data = JSON.parse(r.stdout);
        this.error = null;
      } catch (e) {
        this.error = String(e?.message ?? e);
      }
      this.busy = false;
      cx.notify();
    });
  }

  tone(t, used) {
    return used >= 90 ? t.blocked : used >= 70 ? t.working : t.ansi2;
  }

  // `show`: "used" (0% = nothing spent) or "left" (100% = all of it left); the color
  // always follows how much is used.
  cell(w, now, t, key, show, width) {
    const known = w.used !== null && w.used !== undefined;
    const value = known ? Math.round(show === "left" ? 100 - w.used : w.used) : null;
    const at = w.resets_at && w.resets_at > now ? w.resets_at : null;
    const breakdown = (known && !w.reset ? w.breakdown ?? [] : []).map((part) => `${part.name}: ${part.used}% of monthly budget`).join("; ");
    const tip = (!known ? `${w.name}: renewed since the last reading`
      : `${w.name}: ${Math.round(w.used)}% used, ${Math.round(100 - w.used)}% left`)
      + (at ? `\nresets ${resetLabel(at)} (in ${span(at - now)})` : "")
      + (w.detail ? `\n${w.detail}` : "")
      + (breakdown ? `\n${breakdown}` : "");
    return v_flex().id(key).w(width).flex_none().gap(3).tooltip(tip)
      .child(h_flex().w_full().gap(4).text_size(10.5).line_height(1.05).items_center()
        .child(div().min_w(0).truncate().text_size(10).text_color(t.dim).child(w.name))
        .child(div().flex_none().text_color(known ? t.foreground : t.dim).child(known ? value + "%" : "new"))
        .when(Boolean(at) && width >= 104, el =>
          el.child(div().flex_1().min_w(0).text_right().text_size(9).text_color(t.dim).child(resetLabel(at, width)))))
      .child(div().h(3).w_full().rounded(2).bg(t.hover)
        .when(known, (el) => el.child(div().h_full().rounded(2).bg(this.tone(t, w.used)).w(Math.max(2, (width * Math.min(100, value)) / 100)))));
  }

  mark(a, t) {
    const ic = icon(a.id);
    if (ic) return ic.tint ? svg(ic.icon).size(14).flex_none().text_color(t.foreground) : image(ic.icon).size(14).flex_none();
    return h_flex().size(14).flex_none().rounded(4).bg(t.raised).items_center().justify_center()
      .text_size(9).font_bold().text_color(t.muted).child((a.id[0] ?? "?").toUpperCase());
  }

  row(a, now, t, rail, cols) {
    const stale = a.seen && now - a.seen > STALE;
    const name = NAMES[a.id] ?? a.id;
    const tip = a.error ? `${name}: ${a.error}` : `${name}${a.seen ? `, data from ${span(Math.max(60, now - a.seen))} ago` : ""}`;
    const top = a.windows.reduce((m, w) => Math.max(m, w.used ?? 0), 0);
    const show = this.data?.show ?? "used";
    // The rail: the agent's icon over its tightest window, a bar and a number.
    if (rail) {
      const v = Math.round(show === "left" ? 100 - top : top);
      return v_flex().id(`limit-${a.id}`).h(32).flex_none().items_center().justify_center().gap(4).tooltip(tip)
        .when(Boolean(stale), (el) => el.opacity(0.55))
        .child(h_flex().gap(3).items_center().child(this.mark(a, t))
          .child(div().text_size(10).text_color(a.windows.length ? t.muted : t.dim).child(a.windows.length ? `${v}` : "?")))
        .child(div().w(30).h(3).rounded(2).bg(t.hover)
          .when(a.windows.length > 0, (el) => el.child(div().h_full().rounded(2).bg(this.tone(t, top)).w(Math.max(2, (30 * Math.min(100, v)) / 100)))));
    }
    // Every row uses the same columns (`cols`), so cells line up with or without resets or tags.
    const { lead, slot, hasGrouped, tagW, width, singleWidth } = cols;
    const resets = a.resets?.available ?? 0;
    const rtip = `${resets} limit reset${resets === 1 ? "" : "s"} to spend`
      + (a.resets?.expires_at ? `, the first expires ${resetLabel(a.resets.expires_at)}` : "");
    if (a.rows && a.rows.length > 0) {
      return v_flex().id(`limit-${a.id}`).flex_none().px(8).py(2).rounded(8)
        .when(Boolean(stale), (el) => el.opacity(0.55))
        .children(a.rows.map((r, ri) => {
          const isFirst = ri === 0;
          const isLast = ri === a.rows.length - 1;
          const isTextOnly = Boolean(r.text) && (!r.windows || r.windows.length === 0);
          const rowH = 20;
          const half = Math.floor(rowH / 2);
          const gutter = isFirst
            ? h_flex().id(`limit-name-${a.id}`).w(lead).h(rowH).flex_none().items_center().justify_center().tooltip(tip)
              .child(this.mark(a, t))
            : isLast
              ? h_flex().w(lead).h(rowH).flex_none().items_start()
                .child(div().w(6).flex_none())
                .child(div().w(1).h(half).flex_none().bg(t.border))
                .child(div().w(6).h(1).mt(Math.max(0, half - 1)).flex_none().bg(t.border))
              : h_flex().w(lead).h(rowH).flex_none().justify_center()
                .child(div().w(1).h_full().bg(t.border));
          const body = r.counts
            ? h_flex().gap(8).items_center().tooltip(r.detail ?? r.text).children(r.counts.map(c =>
              h_flex().w(width).gap(4).items_center()
                .child(div().min_w(0).truncate().text_size(10).text_color(t.dim).child(c.name))
                .child(div().flex_none().text_size(11).text_color(t.foreground).child(c.value))))
            : isTextOnly
            ? h_flex().flex_1().min_w(0).h(rowH).items_center().justify_center().tooltip(r.detail ?? r.text)
              .child(div().text_size(11).text_color(t.foreground).child(r.text))
            : h_flex().gap(8).items_center().children(
              r.windows.map((w, wi) => this.cell(w, now, t, `limit-${a.id}-r${ri}-${wi}`, show, r.windows.length === 1 ? singleWidth : width)),
            );
          return h_flex().id(`limit-${a.id}-r${ri}`).h(rowH).flex_none().gap(8).items_center()
            .child(gutter)
            .when(slot > 0, (el) => el.child(h_flex().w(slot - 8).flex_none().gap(2).items_center().text_size(10.5).text_color(t.dim)
              .when(isFirst && resets > 0, (el) => el.tooltip(rtip)
                .child(svg("mods/agent-limits/reset.svg").size(11).text_color(t.dim))
                .child(div().child(String(resets))))))
            .child(h_flex().flex_1().min_w(0).gap(6).items_center()
              .child(h_flex().w(tagW).flex_none().items_center()
                .child(div().truncate().text_size(10.5).text_color(t.dim).child(r.label)))
              .child(body));
        }));
    }
    const cells = h_flex().gap(8).items_center()
      .when(!a.windows.length, (el) => el.child(div().flex_none().text_size(11).text_color(t.dim).child(a.error ? "no data" : "-")))
      .children(a.windows.map((w, i) => this.cell(w, now, t, `limit-${a.id}-${i}`, show, a.windows.length === 1 ? singleWidth : width)));
    return h_flex().id(`limit-${a.id}`).h(20).flex_none().px(8).gap(8).items_center().rounded(8)
      .when(Boolean(stale), (el) => el.opacity(0.55))
      .child(h_flex().id(`limit-name-${a.id}`).w(lead).flex_none().items_center().justify_center().tooltip(tip)
        .child(this.mark(a, t)))
      .when(slot > 0, (el) => el.child(h_flex().id(`limit-resets-${a.id}`).w(slot - 8).flex_none().gap(2).items_center().text_size(10.5).text_color(t.dim)
        .when(resets > 0, (el) => el.tooltip(rtip)
          .child(svg("mods/agent-limits/reset.svg").size(11).text_color(t.dim))
          .child(div().child(String(resets))))))
      .when(hasGrouped, (el) => el.child(h_flex().flex_1().min_w(0).gap(6).items_center()
        .child(h_flex().w(tagW).flex_none().items_center()
          .child(div().truncate().text_size(10.5).text_color(t.dim).child("All")))
        .child(cells)))
      .when(!hasGrouped, (el) => el.child(cells));
  }

  render() {
    const t = theme();
    const rail = this.width < 160;
    const now = Math.floor(Date.now() / 1000);
    const agents = this.data?.agents ?? [];
    // Shared columns: icon, optional resets slot, optional category tag, full-width cells.
    const hasGrouped = agents.some((a) => a.rows?.length > 0);
    const tagW = hasGrouped ? 30 : 0;
    const tagGap = hasGrouped ? 6 : 0;
    const slot = agents.some((a) => a.resets?.available) ? 30 : 0;
    const lead = 14 + slot;
    const n = Math.max(2, ...agents.map((a) => (a.rows?.length ? Math.max(1, ...a.rows.map((r) => r.windows.length)) : a.windows.length)));
    const barArea = Math.max(0, this.width - 32 - lead - 8 - tagW - tagGap);
    const width = Math.max(0, Math.floor((barArea - 8 * (n - 1)) / n));
    const singleWidth = 2 * width + 8;
    const cols = { lead: lead - slot, slot, hasGrouped, tagW, width, singleWidth };
    return v_flex().id("root").size_full().min_h(0).bg(t.chrome).pb(4)
      .on_size_change((size, cx) => { if (Math.abs(size.width - this.width) > 1) { this.width = size.width; cx.notify(); } })
      .child(h_flex().id("limits-head").h(rail ? 14 : 20).flex_none().pl(rail ? 0 : 16).pr(rail ? 0 : 10).items_center().text_size(11.5).text_color(t.dim)
        .when(rail, (el) => el.justify_center().child(div().w(20).h(1).bg(t.border)))
        .cursor_pointer().on_click((_e, cx) => this.refresh(cx, true))
        .tooltip(this.error ?? "Click to refresh")
        .when(!rail, (el) => el.child(div().flex_1().child(this.data?.show === "left" ? "Limits left" : "Limits used")))
        .when(Boolean(this.error), (el) => el.child(div().size(6).flex_none().rounded(3).bg(t.blocked))))
      .child(v_flex().px(rail ? 0 : 8).children(agents.map((a) => this.row(a, now, t, rail, cols))));
  }
}
