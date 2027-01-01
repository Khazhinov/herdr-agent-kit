import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const source = readFileSync("herdr-app/agent-favorites/main.js", "utf8")
  .replace(/^import .*$/gm, "").replace("export default class", "class");
const nodes = new Map();
function element() {
  const el = new Proxy({
    parts: [],
    id(id) { nodes.set(id, this); return this; },
    when(ok, fn) { return ok ? fn(this) : this; },
    child(c) { this.parts.push(c); return this; },
    children(cs) { this.parts.push(...cs); return this; },
    h(height) { this.height = height; return this; },
    on_size_change(fn) { this.resize = fn; return this; },
    loop(property, policy) { this.motion = { property, ...policy }; return this; },
    tooltip(tip) { this.tip = tip; return this; },
  }, { get: (obj, key) => obj[key] ?? (() => el) });
  return el;
}
const words = el => typeof el === "string" ? [el] : el.parts.flatMap(words);
const agent = (id, space) => ({ address: "host/" + id, title: "Bot", status: "working", space: "host/" + id, space_name: space });
const child = (id, parent, labels) => ({ address: "host/" + id, parent: "host/" + parent,
  name: "Bot", state: "live", status: "working", labels });
for (const sort of ["priority", "grouped"]) {
  nodes.clear();
  const mod = runInNewContext(source + "\nnew Agents()", {
    View: class {}, div: element, svg: element, v_flex: element, h_flex: element,
    settings: () => ({ zoom: 1.5 }), layout: () => null, theme: () => ({}), props: () => ({}), panes: () => [], focused: () => null,
    setAgentOrder() {}, shared: key => key === "agents.sort" ? sort : key === "space-groups" ? { groups: [
      { id: "root", name: "Work", folded: true },
      { id: "one", name: "Alpha", parent: "root", spaces: ["host/a"] },
      { id: "two", name: "Beta", parent: "root", spaces: ["host/b", "host/s"] },
    ] } : null,
    agents: () => [agent("a", "common"), { ...agent("b", "common"), pinned: true }, agent("c", "Gamma")],
    spaces: () => [{ id: "host/a", name: "common", tabs: [] }, { id: "host/b", name: "common", tabs: [] },
      { id: "s", name: "Local", tabs: [] }, { id: "host/s", name: "Remote", tabs: [] }],
    terminals: () => [child("c", "a"), child("d", "a", {"herdr.space": "s"}), child("e", "d"),
      { address: "host/b", labels: { "orch.tool": "example", "orch.owner": "a" } }],
    localStorage: { getItem() {}, removeItem() {}, setItem() {} },
  });
  mod.init({}, { timer: { every() {} } });
  mod.render();
  for (const [id, space] of [["ag-host/a", "Work / Alpha / common"], ["ag-host/b", "Work / Beta / common · from Work / Alpha / common"],
    ["sub-host/c", "Gamma"], ["sub-host/d", "Work / Beta / Remote"], ["sub-host/e", "Work / Beta / Remote"]]) {
    const content = words(nodes.get(id));
    assert.ok(content.includes("Bot") && content.includes(space), id + " " + content);
  }
  assert.equal(nodes.get("ag-host/b").height, 36);
  assert.equal(nodes.get("sub-host/d").height, 34);
  assert.ok(nodes.get("agent-title-host/b").tip.includes("\nfrom Work / Alpha / common"));
  const cx = { notify() {} };
  for (const id of ["ag-host/b", "sub-host/d"]) {
    const slot = "path-" + id;
    const text = "text-" + slot;
    nodes.get(slot).resize({ width: 180 }, cx);
    nodes.get(text).resize({ width: 180 }, cx);
    mod.render();
    assert.equal(Object.hasOwn(nodes.get(text), "motion"), false);
    nodes.get(text).resize({ width: 270 }, cx);
    mod.render();
    assert.equal(nodes.get(text).motion.property, "left");
    assert.equal(nodes.get(text).motion.to, -60);
    nodes.get(slot).resize({ width: 300 }, cx);
    mod.render();
    assert.equal(Object.hasOwn(nodes.get(text), "motion"), false);
  }
  assert.ok(!nodes.has("ag-host/c"));
}
console.log("Agent space captions: PASS");
