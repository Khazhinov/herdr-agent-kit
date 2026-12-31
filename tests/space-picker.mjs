import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const source = readFileSync("herdr-app/space-groups/main.js", "utf8")
  .replace(/^import .*$/gm, "").replace("export default class", "class").replaceAll("export function", "function");
const machine = "herdr-wsl", folder = "/work/a b";
const list = [{ id: "old", machine, folder }];
const state = { groups: [{ id: "g", machine, spaces: [], folded: true }] };
const shared = { "space-groups": state }, calls = [], errors = [];
let path = null, code = 0, task, file = '["other/one"]';
const menu = { id: "g" };
const sidebar = runInNewContext(source + "\nnew Spaces()", {
  View: class {}, props: () => ({ menu }), appHome: () => "/app",
  readTextFile: async () => file,
  writeTextFile: async (path, value, expected) => {
    assert.equal(path, "/app/space-favorites.json");
    assert.equal(expected, file);
    file = value;
  },
  machines: () => [], spaces: () => list, panes: () => [], window: () => ({ platform: "windows" }),
  shared: k => shared[k], setShared: (k, v) => shared[k] = v,
  pickFolder: async () => path, exec: async () => ({ code, stdout: folder + "\n" }),
  run: (action, args) => calls.push([action, args.machine, args.folder]),
  notify: e => errors.push(e)
});
Object.assign(sidebar, { shown: new Set(), born: {}, due: () => new Set() });
const tick = async () => {
  sidebar.checkNew({ spawn(f) { task = f(this); }, notify() {} });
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

// A starred space in a folded subgroup appears with its ancestors, without changing the normal tree.
const folders = [
  { id: "a", machine, folded: true, spaces: ["old"] },
  { id: "b", machine, parent: "a", spaces: ["right"] },
  { id: "c", machine, spaces: [] },
];
shared["space-groups"] = { groups: folders };
Object.assign(sidebar, {
  only: true, filterFolds: new Set(), stars: new Set(["right"]), of: {}, anchor: {},
  row: r => r.w.id, groupRow: (g, depth, count) => [g.id, depth, count],
});
const draw = () => Array.from(sidebar.tree(list.filter(w => w.machine === machine).map(w => ({ w })), machine, {}));
assert.deepEqual(draw(), [["a", 0, 1], ["b", 1, 1], "right"]);
sidebar.filterFolds.add("b");
assert.deepEqual(draw(), [["a", 0, 1], ["b", 1, 1]]);
sidebar.only = false;
assert.deepEqual(draw(), [["a", 0, 2], ["c", 0, 0]]);

// The space menu updates the shared file even if the agent roster changes.
menu.space = "right";
sidebar.menuItems().find(row => row[0] === "Add to favorites")[2]();
await tick();
assert.deepEqual(JSON.parse(file), ["other/one", "right"]);
menu.active = true;
sidebar.menuItems().find(row => row[0] === "Remove from favorites")[2]();
await tick();
assert.deepEqual(JSON.parse(file), ["other/one"]);
assert.equal(errors.length, 1);
