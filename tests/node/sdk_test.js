// Run by tests/test_preview.py when Node is installed (no packages): the preview's mock host replays
// spec/vectors/space-sdk-v1.json, and the reference client (sdk/fidune-space.js) talks to it in a fake frame.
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
const aiDoc = JSON.parse(fs.readFileSync(path.join(root, "spec", "vectors", "space-sdk-ai-v1.json"), "utf8"));
if (aiDoc.format !== doc.format || aiDoc.cases.length < 20) failures.push("space-sdk-ai-v1.json");
for (const c of doc.cases.concat(aiDoc.cases)) {
  let now = 0;  // the vectors' clock: "wait:<ms>" moves it
  const host = makeHost(Object.assign({}, c.host, { clock: () => now }));
  const got = [];
  for (const m of c.msgs) {
    if (m === "pause") { host.pause(); continue; }
    if (m === "resume") { host.resume(); continue; }
    if (m === "load") { host.load(); continue; }
    if (typeof m === "string" && m.startsWith("wait:")) { now += Number(m.slice(5)); continue; }
    const r = host.handle(m);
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
    crypto: require("crypto").webcrypto,  // a frame's crypto.getRandomValues (ai.text's ref)
  };
  const sent = [];
  ctx.parent = {
    postMessage: (msg, target) => {
      if (target !== "*") failures.push("the client must post to '*' (only its parent listens)");
      sent.push(JSON.parse(JSON.stringify(msg)));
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
  ctx.sent = sent;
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

  // ai.text (SPC-36, alpha, off by default): one ai_text message, a fresh 32-hex ref per call, a given ref kept,
  // the gateway's value passed through untouched, a 60 s wait (other calls keep 10 s), e.ref on any refusal.
  const aiHost = { profile: "local", kind: "tool", services: ["ai"], index: [], agents: [],
                   ai: { classes: ["text.fast"], payer: "creator" } };
  const value = { text: "Try the corner.", class: "text.fast", units: { in: 12, cached: 0, out: 5 }, credits: 0.02,
                  price_version: "p1" };
  f = frame(Object.assign({}, aiHost, { aiReply: () => value }));
  const msgs = [{ role: "user", content: "A hint?" }];
  const got = await f.Fidune.ai.text({ class: "text.fast", messages: msgs });
  if (JSON.stringify(got) !== JSON.stringify(value)) failures.push(`ai.text value: ${JSON.stringify(got)}`);
  await f.Fidune.ai.text({ class: "text.fast", messages: msgs });
  const [m1, m2] = f.sent;
  if (m1.op !== "ai_text" || JSON.stringify(Object.keys(m1.args).sort()) !== '["class","messages","ref"]')
    failures.push(`ai.text message: ${JSON.stringify(m1)}`);
  if (!/^[0-9a-f]{32}$/.test(m1.args.ref) || m1.args.ref === m2.args.ref) failures.push(`ai.text refs ${m1.args.ref} ${m2.args.ref}`);
  const mine = "0123456789abcdef0123456789abcdef";
  await f.Fidune.ai.text({ class: "text.fast", messages: msgs, ref: mine });
  if (f.sent[2].args.ref !== mine) failures.push("ai.text keeps the ref it is given (the retry after unknown)");
  // PNM-18: a conversation id passes through unchanged; the client never makes one up
  const conv = "fedcba9876543210fedcba9876543210";
  await f.Fidune.ai.text({ class: "text.fast", messages: msgs, conversation: conv });
  if (f.sent[3].args.conversation !== conv || f.sent[3].args.ref === conv) failures.push("ai.text conversation");
  if ("conversation" in f.sent[0].args) failures.push("ai.text made up a conversation");
  if (Object.isFrozen(f.Fidune.ai) !== true) failures.push("Fidune.ai is frozen");
  await expectCode(f.Fidune.ai.text({ class: "text.deep", messages: msgs }), "bad_args", "undeclared class");

  f = frame(Object.assign({}, aiHost, { ai_offline: true }));
  try { await f.Fidune.ai.text({ class: "text.fast", messages: msgs }); failures.push("offline AI resolved"); }
  catch (e) {
    if (e.code !== "not_available" || e.ref !== f.sent[0].args.ref) failures.push(`not_available: ${e.code} ${e.ref}`);
    if (!/^Fidune SDK: not_available: AI is not available right now$/.test(e.message)) failures.push(`words: ${e.message}`);
  }

  // unknown: the outcome is not known; the error carries the ref, and a retry with it names the same call.
  f = frame(aiHost, false);
  const pu = f.Fidune.ai.text({ class: "text.fast", messages: msgs });
  const tu = f.timers[f.timers.length - 1];
  if (tu.ms !== 60000) failures.push(`ai.text timeout ${tu.ms}`);
  f.emit({ fidune: "1", re: f.sent[0].id, ok: false, err: "unknown" });
  try { await pu; failures.push("unknown resolved"); }
  catch (e) {
    if (e.code !== "unknown" || e.ref !== f.sent[0].args.ref) failures.push(`unknown: ${e.code} ${e.ref}`);
    if (e.message.indexOf("try again with the same ref") < 0) failures.push(`unknown words: ${e.message}`);
    f.Fidune.ai.text({ class: "text.fast", messages: msgs, ref: e.ref });
    if (f.sent[1].args.ref !== f.sent[0].args.ref) failures.push("retry with e.ref");
  }
  // no answer in 60 s: offline, with the ref (the call may still have happened)
  const pt = f.Fidune.ai.text({ class: "text.fast", messages: msgs });
  f.timers[f.timers.length - 1].fn();
  try { await pt; failures.push("ai timeout resolved"); }
  catch (e) { if (e.code !== "offline" || e.ref !== f.sent[2].args.ref) failures.push(`ai timeout: ${e.code} ${e.ref}`); }
  // other calls: no ref on their errors
  try { const q = f.Fidune.ready(); f.timers[f.timers.length - 1].fn(); await q; }
  catch (e) { if (e.ref !== undefined || f.timers[f.timers.length - 1].ms !== 10000) failures.push("ready: no ref, 10 s"); }

  console.log(JSON.stringify({ ok: failures.length === 0, cases: doc.cases.length + aiDoc.cases.length, failures }));
})().catch((e) => { console.log(JSON.stringify({ ok: false, failures: [String(e && e.stack || e)] })); });
