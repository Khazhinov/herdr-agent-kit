import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const source = readFileSync("herdr-app/space-groups/main.js", "utf8")
  .replace(/^import .*$/gm, "").replace("export default class", "class").replaceAll("export function", "function");
const machine = "herdr-wsl", folder = "/work/a b";
const list = [{ id: "old", machine, folder }];
const state = { groups: [{ id: "g", machine, spaces: [], folded: true }] };
const shared = { "space-groups": state }, calls = [], errors = [];
let path = null, code = 0, task;
const sidebar = runInNewContext(source + "\nnew Spaces()", {
  View: class {}, props: () => ({ menu: { id: "g" } }),
  spaces: () => list, panes: () => [], window: () => ({ platform: "windows" }),
  shared: k => shared[k], setShared: (k, v) => shared[k] = v,
  pickFolder: async () => path, exec: async () => ({ code, stdout: folder + "\n" }),
  run: (action, args) => calls.push([action, args.machine, args.folder]),
  notify: e => errors.push(e)
});
Object.assign(sidebar, { shown: new Set(), born: {}, due: () => new Set() });
const tick = async () => {
  sidebar.checkNew({ spawn: f => { task = f(); }, notify() {} });
  await task;
};
const click = () => sidebar.menuItems().find(row => row[0] === "New space here…")[2]();
click(); await tick();
assert.equal(calls.length, 0);
path = "D:\\work\\a b";
code = 1;
click(); await tick();
assert.equal(errors.length, 1);
assert.equal(calls.length, 0);
code = 0;
click(); await tick();
assert.deepEqual(calls, [["space.new", machine, folder]]);
list.push({ id: "wrong", folder, machine: null });
await tick();
list.push({ id: "right", folder, machine });
await tick();
await tick();
const group = shared["space-groups"].groups[0];
assert.equal(group.spaces.join(), "right");
assert.equal(group.folded, false);
