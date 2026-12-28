// The preview's mock Fidune host (spec/space-sdk.md): the checks of fidune_agents/sdk_check.py in JavaScript, plus
// in-memory values for ok replies. Used by preview_host.html and, under Node, by tests/test_preview.py, which replays
// spec/vectors/space-sdk-v1.json through it. No network, no storage; the clock is cfg.clock() (Date.now in the preview,
// a test clock under Node) and only the rate limits read it. Lists and seen ops use own-property lookups only.
(function (g) {
  "use strict";
  var VERSION = "1";
  var OPS = ["ready", "start", "finish", "best", "board", "save", "load", "join", "checkin", "vote", "share",
             "challenge", "open_agent", "open_booking", "open_experience", "ai_text"];
  var MAX_ID = 2147483647, MAX_ARGS = 16384, MAX_SAVE = 12000, MAX_MOVES = 200, MAX_DEPTH = 32;
  var HOUSE_OPS = ["ready", "open_experience"];
  var NOT_IN_PROFILE = { local: ["start", "finish", "best", "board", "challenge"], ranked: ["challenge"],
                         friend_challenge: [] };
  var NEEDS = { start: "attempts", finish: "attempts", best: "attempts", board: "rankings", save: "progress",
                load: "progress", join: "checkin", checkin: "checkin", vote: "vote", share: "share",
                challenge: "attempts", ai_text: "ai" };
  var EMPTY = ["ready", "start", "best", "board", "load", "join", "checkin", "share", "challenge"];
  var ID = /^[a-z0-9][a-z0-9.-]{0,63}$/, AGENT = /^[a-z0-9]+(\.[a-z0-9-]+)+$/, POINTER = /^\/data\/[a-z0-9][a-z0-9_-]*$/;
  var LONE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(^|[^\uD800-\uDBFF])[\uDC00-\uDFFF]/;
  // Why a refusal happened, as a rule id for the preview log (SBA-02).
  var RULE = { budget: "SPC-11.profile", unsupported: "SPC-10.services", paused: "SPC-09.pause",
               not_joined: "SPC-10.checkin", bad_args: "SPC-10.args", rate_limited: "SPC-09.rate",
               cancelled: "SPC-09.confirm", not_available: "SPC-36.preview" };
  // Security review 2026-12-20 (M6): the message rate, the per-operation limits and the confirmation sheet.
  var MSG_LIMIT = 50, MSG_WINDOW_MS = 1000;
  var OP_EVERY_MS = new Map([["save", 10000], ["vote", 10000], ["checkin", 60000]]);
  var CONFIRM = ["open_agent", "open_booking", "share"];
  // ai_text (SPC-36, alpha, off by default): the entry's classes, 1..100 turns, a 32-hex ref, max_out 1..8192.
  var AI_KEYS = ["class", "conversation", "max_out", "messages", "ref", "system"], AI_MAX_MESSAGES = 100, AI_MAX_OUT = 8192;
  var REF = /^[0-9a-f]{32}$/;
  function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }

  // Only what JSON can hold: a structured clone also delivers Date, Map, typed arrays and sparse arrays.
  function isObj(v) {
    if (v === null || typeof v !== "object" || Array.isArray(v)) return false;
    var proto = Object.getPrototypeOf(v);
    return proto === Object.prototype || proto === null;
  }

  function plain(v, depth) {
    if (depth > MAX_DEPTH) return false;
    if (v === null || typeof v === "boolean" || typeof v === "string" && !LONE.test(v)) return true;
    if (typeof v === "number") return isFinite(v);
    if (Array.isArray(v)) {
      for (var i = 0; i < v.length; i++) if (!(i in v) || !plain(v[i], depth + 1)) return false;
      return true;
    }
    if (isObj(v)) return Object.keys(v).every(function (k) { return !LONE.test(k) && plain(v[k], depth + 1); });
    return false;
  }

  function bytes(v) { return new TextEncoder().encode(JSON.stringify(v)).length; }
  function keysAre(o, ks) { var k = Object.keys(o).sort(); return k.length === ks.length && ks.every(function (x, i) { return k[i] === x; }); }

  function makeHost(cfg) {
    // index / agents null: preview without --space accepts any well-formed id (and logs it); the vectors give lists.
    var services = cfg.services || [];
    var index = cfg.index === null ? null : cfg.index || [], agents = cfg.agents === null ? null : cfg.agents || [];
    function listed(list, id) { return list === null || list.indexOf(id) >= 0; }
    var lastId = 0, paused = false, attemptOpen = false, joined = false, checkins = 0;
    var saved = null, best = null, attempt = 0, seed = cfg.seed || 1;
    var clock = typeof cfg.clock === "function" ? cfg.clock : function () { return Date.now(); };
    var confirm = typeof cfg.confirm === "function" ? cfg.confirm : function () { return cfg.confirms !== false; };
    var windowStart = null, windowCount = 0, lastOp = new Map();
    // cfg.ai: the entry's {classes, payer}; cfg.ai_offline: no gateway behind this host (the preview), so a
    // well-formed ai_text answers not_available and nothing leaves; else cfg.aiReply(args) is the gateway's value.
    var ai = cfg.ai || {}, aiAgreed = false;
    var self = { lastRule: null, rateLimited: 0 };

    function err(id, code, why) {
      self.lastRule = code === "bad_args" && why ? why : RULE[code] || null;
      if (cfg.kind === "house" && code === "unsupported") self.lastRule = "SPC-24.sdk";
      return { fidune: VERSION, re: id, ok: false, err: code };
    }

    function argsProblem(op, args) {
      if (EMPTY.indexOf(op) >= 0) {
        if (Object.keys(args).length) return ["bad_args"];
        if (op === "checkin" && !joined) return ["not_joined"];
        return null;
      }
      if (op === "finish") {
        if ("score" in args) return ["bad_args", "SPC-10.scoring"];
        var moves = args.moves;
        if (!keysAre(args, ["moves"]) || !Array.isArray(moves) || moves.length > MAX_MOVES) return ["bad_args"];
        for (var i = 0; i < moves.length; i++) {
          var mv = moves[i];
          if (!isObj(mv) || !keysAre(mv, ["set", "value"]) || typeof mv.set !== "string" || !POINTER.test(mv.set)) return ["bad_args"];
        }
        return attemptOpen ? null : ["bad_args"];
      }
      if (op === "save") return keysAre(args, ["data"]) && bytes(args.data) <= MAX_SAVE ? null : ["bad_args"];
      if (op === "ai_text") return aiProblem(args) ? ["bad_args", "SPC-36.args"] : null;
      if (op === "vote") {
        var o = args.option;
        return keysAre(args, ["option"]) && typeof o === "number" && Number.isInteger(o) && o >= 0 && o < (cfg.options || 0)
          ? null : ["bad_args"];
      }
      var id = args.id;
      if (!keysAre(args, ["id"]) || typeof id !== "string") return ["bad_args"];
      if (op === "open_experience") return ID.test(id) && listed(index, id) ? null : ["bad_args"];
      return AGENT.test(id) && id.length <= 120 && listed(agents, id) ? null : ["bad_args"];
    }

    function aiProblem(args) {
      var ks = Object.keys(args);
      if (!ks.every(function (k) { return AI_KEYS.indexOf(k) >= 0; })) return true;
      if (!has(args, "class") || !has(args, "messages") || !has(args, "ref")) return true;
      if (!Array.isArray(ai.classes) || typeof args.class !== "string" || ai.classes.indexOf(args.class) < 0) return true;
      var m = args.messages;
      if (!Array.isArray(m) || m.length < 1 || m.length > AI_MAX_MESSAGES) return true;
      for (var i = 0; i < m.length; i++) {
        var t = m[i];
        if (!isObj(t) || !keysAre(t, ["content", "role"]) || (t.role !== "user" && t.role !== "assistant") ||
            typeof t.content !== "string" || !t.content) return true;
      }
      if (has(args, "system") && typeof args.system !== "string") return true;
      if (has(args, "max_out") && !(Number.isInteger(args.max_out) && args.max_out >= 1 && args.max_out <= AI_MAX_OUT)) return true;
      if (has(args, "conversation") && (typeof args.conversation !== "string" || !REF.test(args.conversation))) return true;
      return typeof args.ref !== "string" || !REF.test(args.ref);
    }

    function value(op, args) {
      switch (op) {
        case "ready": return { sdk: VERSION, profile: cfg.profile, round: 1, joined: joined, best: best,
                               safeArea: { top: 47, right: 0, bottom: 34, left: 0 }, textScale: 1, reduceMotion: false };
        case "start": attempt += 1; return { attempt: attempt, seed: (seed * 7919 + attempt) % 2147483647, round: 1, best: best };
        case "finish": return { finished: true, score: null, best: best };  // the plane replays the moves; the mock does not score
        case "best": return { best: best };
        case "board": return { rows: [{ rank: 1, alias: "sunny-otter", score: 900 }], you: null };
        case "load": return { data: saved };
        case "save": saved = args.data; return {};
        case "join": joined = true; return { joined: true, checkins: checkins };
        case "checkin": checkins += 1; return { joined: true, checkins: checkins };
        case "vote": return { counts: null };
        case "ai_text": return typeof cfg.aiReply === "function" ? cfg.aiReply(args) : {};
        default: return {};
      }
    }

    // A new frame document: ids and session state start again; the rate limits do not (spec/space-sdk.md).
    self.load = function () { lastId = 0; paused = false; attemptOpen = false; joined = false; };
    self.pause = function () { paused = true; };
    self.resume = function () { paused = false; };
    self.handle = function (msg) {
      self.lastRule = null;
      if (!isObj(msg) || !("fidune" in msg)) return null;
      var id = msg.id;
      if (typeof id !== "number" || !Number.isInteger(id) || id < 1 || id > MAX_ID) return null;
      if (id <= lastId) return err(id, "bad_args");
      lastId = id;
      var now = clock();
      if (windowStart === null || now - windowStart >= MSG_WINDOW_MS) { windowStart = now; windowCount = 0; }
      windowCount += 1;
      if (windowCount > MSG_LIMIT) { self.rateLimited += 1; return err(id, "rate_limited"); }
      if (msg.fidune !== VERSION) return err(id, "unsupported");
      if (!keysAre(msg, ["args", "fidune", "id", "op"]) || !isObj(msg.args)) return err(id, "bad_args");
      var op = msg.op, args = msg.args;
      if (typeof op !== "string" || OPS.indexOf(op) < 0) return err(id, "unsupported");  // never `op in` a table
      if (paused && op !== "ready") return err(id, "paused");
      if (cfg.kind === "house" && HOUSE_OPS.indexOf(op) < 0) return err(id, "unsupported");
      if (!plain(args, 0) || bytes(args) > MAX_ARGS) return err(id, "bad_args");
      if (NOT_IN_PROFILE[cfg.profile].indexOf(op) >= 0) return err(id, "budget");
      if (has(NEEDS, op) && services.indexOf(NEEDS[op]) < 0) return err(id, "unsupported");
      var problem = argsProblem(op, args);
      if (problem) return err(id, problem[0], problem[1]);
      if (OP_EVERY_MS.has(op) && lastOp.has(op) && now - lastOp.get(op) < OP_EVERY_MS.get(op)) return err(id, "budget");
      if (CONFIRM.indexOf(op) >= 0 && !confirm(op, args)) return err(id, "cancelled");
      if (op === "ai_text") {
        // The first AI call shows what is sent and to whom (SPC-36); a yes holds for this experience.
        if (!aiAgreed) { if (!confirm(op, args)) return err(id, "cancelled"); aiAgreed = true; }
        if (cfg.ai_offline) return err(id, "not_available");
      }
      if (OP_EVERY_MS.has(op)) lastOp.set(op, now);
      if (op === "start") attemptOpen = true;
      else if (op === "finish") attemptOpen = false;
      return { fidune: VERSION, re: id, ok: true, value: value(op, args) };
    };
    return self;
  }

  g.FiduneMockHost = { makeHost: makeHost, VERSION: VERSION };
})(globalThis);
