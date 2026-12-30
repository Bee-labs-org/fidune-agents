// Run by tests/test_preview.py when Node is installed (no packages): the preview's mock host replays
// spec/vectors/space-sdk-v1.json and space-sdk-v2.json, and the reference client (sdk/fidune-space.js) talks to it in a fake frame.
// Prints one JSON line {ok, failures}.
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const root = path.resolve(__dirname, "..", "..");
require(path.join(root, "fidune_agents", "preview_mock.js"));
const { makeHost } = globalThis.FiduneMockHost;
const failures = [];

const doc = JSON.parse(fs.readFileSync(path.join(root, "spec", "vectors", "space-sdk-v1.json"), "utf8"));
// v2 (AG-4): every v1 case, plus {"hold": msg} (an operation that keeps running) and "done:<op>" (its reply sent).
const doc2 = JSON.parse(fs.readFileSync(path.join(root, "spec", "vectors", "space-sdk-v2.json"), "utf8"));
if (doc2.format !== "fidune.space-sdk-vectors.v2" || doc2.cases.length <= doc.cases.length) failures.push("space-sdk-v2.json");
for (const c of doc.cases.concat(doc2.cases)) {
  let now = 0;  // the vectors' clock: "wait:<ms>" moves it
  const host = makeHost(Object.assign({}, c.host, { clock: () => now }));
  const got = [];
  for (const m of c.msgs) {
    if (m === "pause") { host.pause(); continue; }
    if (m === "resume") { host.resume(); continue; }
    if (m === "load") { host.load(); continue; }
    if (typeof m === "string" && m.startsWith("wait:")) { now += Number(m.slice(5)); continue; }
    if (typeof m === "string" && m.startsWith("done:")) { host.done(m.slice(5)); continue; }
    const held = m !== null && typeof m === "object" && Object.keys(m).length === 1 && "hold" in m;
    const r = held ? host.handle(m.hold, { hold: true }) : host.handle(m);
    got.push(r === null ? "ignored" : r.ok ? "ok" : { err: r.err });
  }
  if (JSON.stringify(got) !== JSON.stringify(c.expect)) failures.push(`${c.name}: ${JSON.stringify(got)}`);
}

// What a structured clone can carry but JSON cannot: refused as bad_args, like the Python twin's non-JSON values.
{
  const cfg = doc.cases.find((c) => c.name === "save-12000-bytes").host;
  const sparse = [1, 2]; sparse[5] = 3;
  for (const [name, data] of [["date", new Date(0)], ["map", new Map()], ["typed-array", new Uint8Array(2)],
                              ["sparse-array", sparse], ["class-instance", new (class P {})()]]) {
    const r = makeHost(cfg).handle({ fidune: "1", id: 1, op: "save", args: { data } });
    if (!r || r.ok || r.err !== "bad_args") failures.push(`non-JSON ${name}: ${JSON.stringify(r)}`);
  }
  const ok = makeHost(cfg).handle({ fidune: "1", id: 1, op: "save", args: { data: Object.assign(Object.create(null), { a: 1 }) } });
  if (!ok || !ok.ok) failures.push(`null-prototype object: ${JSON.stringify(ok)}`);
}

// A fake frame: parent.postMessage goes to the mock host; replies come back as message events from the parent.
function frame(cfg, answer = true) {
  const listeners = [];
  const timers = [];
  const host = makeHost(cfg);
  const ctx = {
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
    clearTimeout: (t) => { if (timers[t - 1]) timers[t - 1].fn = null; },
    addEventListener: (type, fn) => { if (type === "message") listeners.push(fn); },
    Promise, Object, Error,
  };
  ctx.parent = {
    postMessage: (msg, target) => {
      if (target !== "*") failures.push("the client must post to '*' (only its parent listens)");
      if (!answer) return;
      const reply = host.handle(JSON.parse(JSON.stringify(msg)));
      if (reply) Promise.resolve().then(() => listeners.forEach((fn) => fn({ source: ctx.parent, data: reply })));
    },
  };
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(root, "sdk", "fidune-space.js"), "utf8"), ctx);
  ctx.emit = (data, source) => listeners.forEach((fn) => fn({ source: source || ctx.parent, data }));
  ctx.timers = timers;
  return ctx;
}

async function expectCode(p, code, name) {
  try { await p; failures.push(`${name}: resolved, want ${code}`); }
  catch (e) { if (e.code !== code) failures.push(`${name}: ${e.code}, want ${code}`); }
}

(async () => {
  const ranked = { profile: "ranked", kind: "game", services: ["attempts", "rankings", "progress"], index: ["a.b"], agents: [] };
  let f = frame(ranked);
  const info = await f.Fidune.ready();
  if (info.profile !== "ranked" || info.sdk !== "1") failures.push("ready value");
  const a = await f.Fidune.start();
  if (typeof a.seed !== "number") failures.push("start value");
  const done = await f.Fidune.finish([{ set: "/data/r1", value: 250 }]);
  if (done.finished !== true) failures.push("finish value");
  await f.Fidune.save({ level: 3 });
  const loaded = await f.Fidune.load();
  if (!loaded.data || loaded.data.level !== 3) failures.push("save then load");
  await f.Fidune.openExperience("a.b");
  await expectCode(f.Fidune.openExperience("c.d"), "bad_args", "open an id the Space does not list");
  await expectCode(f.Fidune.challenge(), "budget", "ranked challenge");
  await expectCode(f.Fidune.vote(0), "unsupported", "vote without the service");
  if (Object.isFrozen(f.Fidune) !== true) failures.push("the client object is frozen");

  f = frame({ profile: "local", kind: "game", services: ["share"], index: [], agents: [] });
  await expectCode(f.Fidune.start(), "budget", "local start");
  await expectCode(f.Fidune.board(), "budget", "local board");

  f = frame({ profile: "local", kind: "house", services: [], index: ["x.y"], agents: [] });
  await f.Fidune.openExperience("x.y");
  await expectCode(f.Fidune.save(1), "unsupported", "house save");

  // events: pause and resume reach listeners; messages from anyone but the parent are ignored
  f = frame(ranked);
  let paused = 0;
  const onPause = () => { paused += 1; };
  f.Fidune.on("pause", onPause);
  f.emit({ fidune: "1", event: "pause" });
  f.emit({ fidune: "1", event: "pause" }, { other: true });
  f.Fidune.off("pause", onPause);
  f.emit({ fidune: "1", event: "pause" });
  if (paused !== 1) failures.push(`pause events: ${paused}`);

  // L6 (security review 2026-12-20): an event or reply named after Object.prototype reaches nothing and throws nothing
  f = frame(ranked);
  for (const name of ["constructor", "__proto__", "toString", "hasOwnProperty"]) {
    try {
      f.emit({ fidune: "1", event: name });
      f.emit({ fidune: "1", re: name, ok: true, value: 1 });
    } catch (e) { failures.push(`event ${name} threw ${e}`); }
  }
  try { f.Fidune.on("constructor", () => {}); failures.push("on(constructor) accepted"); }
  catch (e) { if (e.code !== "bad_args") failures.push(`on(constructor): ${e.code}`); }
  const ok = await f.Fidune.ready();
  if (!ok || ok.sdk !== "1") failures.push("ready after prototype names");

  // M6: rate_limited and cancelled reach the creator as error codes
  f = frame(Object.assign({}, ranked, { services: ["attempts", "rankings", "share"], agents: ["ai.fidune.coach"],
                                        confirms: false }));
  await expectCode(f.Fidune.share(), "cancelled", "share declined");
  await expectCode(f.Fidune.openAgent("ai.fidune.coach"), "cancelled", "open agent declined");

  // no answer in 10 s -> offline
  f = frame(ranked, false);
  const p = f.Fidune.ready();
  const t = f.timers[f.timers.length - 1];
  if (t.ms !== 10000) failures.push(`timeout ${t.ms}`);
  t.fn();
  await expectCode(p, "offline", "timeout");

  console.log(JSON.stringify({ ok: failures.length === 0, cases: doc.cases.length, failures }));
})().catch((e) => { console.log(JSON.stringify({ ok: false, failures: [String(e && e.stack || e)] })); });
