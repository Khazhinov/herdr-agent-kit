import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const source = readFileSync("herdr-app/agent-limits/main.js", "utf8")
  .replace(/^import .*$/gm, "").replace("export default class", "class");
const at = new Date(2027, 0, 6, 8, 5).getTime() / 1000;
const ru = { days: "Вс Пн Вт Ср Чт Пт Сб".split(" "), time: "H:mm", date: "dd.MM.yyyy", sep: "." };
const us = { days: "Sun Mon Tue Wed Thu Fri Sat".split(" "), time: "h:mm tt", date: "M/d/yyyy", sep: "/", am: "AM", pm: "PM" };
let cache = null, response = null, task;
const cx = { notify() {}, spawn(fn) { task = fn(cx); } };

function element() {
  const node = { children: [], child(c) { this.children.push(c); return this; }, when(ok, fn) { return ok ? fn(this) : this; } };
  const nodeProxy = new Proxy(node, { get: (obj, key) => obj[key] ?? (() => nodeProxy) });
  return nodeProxy;
}

function load(platform = "windows") {
  return runInNewContext(source + "\nnew AgentLimits()", {
    View: class {}, window: () => ({ platform }), appHome: () => "/app",
    div: element, h_flex: element, v_flex: element,
    readTextFile: async () => cache,
    writeTextFile: async (_, text, old) => { assert.equal(old, cache); cache = text; },
    exec: async () => ({ code: response ? 0 : 1, stdout: typeof response === "string" ? response : JSON.stringify(response) }),
  });
}
let mod = load();
function row(width = 140, now = at - 1) {
  const cell = mod.cell({ name: "5h", used: 100, resets_at: at }, now, {}, "test", "used", width);
  return cell.children[0].children.map(el => el.children[0]);
}
async function refresh(value) {
  response = value;
  mod.refreshFormat(cx);
  await task;
}

await refresh(null);
assert.deepEqual(row(), ["5h", "100%", "08:05"]);
await refresh(ru);
assert.deepEqual(row(), ["5h", "100%", "Ср 06.01 8:05"]);
assert.equal(row(104)[2], "Ср 8:05");
assert.equal(row(103).length, 2);
assert.equal(row(140, at).length, 2);
mod = load();
await refresh("broken");
assert.equal(row()[2], "Ср 06.01 8:05");
await refresh(us);
assert.equal(row()[2], "Wed 01/06 8:05 AM");
mod = load("linux");
await refresh('abday="Sun;Mon;Tue;Wed;Thu;Fri;Sat"\nd_fmt="%d/%m/%Y"\nt_fmt="%H:%M:%S"');
assert.equal(row()[2], "Wed 06/01 08:05");
console.log("Agent limits: PASS");
