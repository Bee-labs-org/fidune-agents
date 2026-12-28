// Fidune Space SDK v1 client (spec/space-sdk.md). Copy this file into your bundle; it loads nothing else.
// Each method sends one typed message to the Fidune host page and returns a promise. Apache-2.0.
(function (g) {
  "use strict";
  var V = "1";
  var TIMEOUT = 10000;
  // ai.text waits longer: a deep answer takes time. No answer then is "offline", and the outcome is unknown.
  var AI_TIMEOUT = 60000;
  var OPS = {
    ready: "ready", start: "start", finish: "finish", best: "best", board: "board", save: "save", load: "load",
    join: "join", checkin: "checkin", vote: "vote", share: "share", challenge: "challenge",
    openAgent: "open_agent", openBooking: "open_booking", openExperience: "open_experience"
  };
  // What each refusal means, in plain words (the error's message); programs check `code`.
  var WORDS = {
    bad_args: "the call's arguments are wrong", budget: "not allowed now for this experience",
    paused: "Fidune paused the experience", stopped: "this experience was stopped", not_joined: "join first",
    offline: "no answer from Fidune", consent_needed: "the person has to agree in Fidune first",
    unsupported: "not available to this experience", rate_limited: "too many messages, slow down",
    cancelled: "the person said no", not_enabled: "AI is not switched on here",
    no_payer: "nobody pays for this AI call", not_open: "this way of using AI is not open yet",
    not_sellable: "this AI class is not available yet", no_price: "this AI class has no price yet",
    no_terms: "the AI provider's terms are not on file", data_not_allowed: "this text may not go to the AI",
    credits_limit: "the AI limit is reached", not_available: "AI is not available right now",
    unknown: "not known yet if it worked: try again with the same ref", too_large: "the request is too large"
  };
  var next = 1;
  // A Map and a null-prototype object: a reply's `re` or an event name never reaches Object.prototype.
  var waiting = new Map();
  var listeners = Object.create(null);
  listeners.pause = [];
  listeners.resume = [];

  function fail(code, ref) {
    var e = new Error("Fidune SDK: " + code + (Object.prototype.hasOwnProperty.call(WORDS, code) ? ": " + WORDS[code] : ""));
    e.code = code;
    if (ref !== undefined) e.ref = ref;
    return e;
  }

  function send(name, args, ms) {
    return new Promise(function (resolve, reject) {
      var id = next++;
      var timer = g.setTimeout(function () {
        waiting.delete(id);
        reject(fail("offline", args.ref));
      }, ms || TIMEOUT);
      waiting.set(id, { resolve: resolve, reject: reject, timer: timer, ref: args.ref });
      var msg = { fidune: V, id: id, args: args };
      msg["op"] = name;
      g.parent.postMessage(msg, "*");
    });
  }

  // 32 hex characters: one per AI call, so a retry after `unknown` names the same call (charged once).
  function ref() {
    var b = new Uint8Array(16), s = "";
    g.crypto.getRandomValues(b);
    for (var i = 0; i < 16; i++) s += (b[i] + 256).toString(16).slice(1);
    return s;
  }

  g.addEventListener("message", function (event) {
    var d = event.data;
    if (event.source !== g.parent || !d || d.fidune !== V) return;
    if (typeof d.event === "string" && listeners[d.event]) {
      listeners[d.event].slice().forEach(function (fn) { fn(); });
      return;
    }
    var w = waiting.get(d.re);
    if (!w) return;
    waiting.delete(d.re);
    g.clearTimeout(w.timer);
    if (d.ok === true) w.resolve(d.value === undefined ? {} : d.value);
    else w.reject(fail(typeof d.err === "string" ? d.err : "bad_args", w.ref));
  });

  var api = {
    version: V,
    on: function (event, fn) {
      if (!listeners[event]) throw fail("bad_args");
      listeners[event].push(fn);
    },
    off: function (event, fn) {
      if (listeners[event]) listeners[event] = listeners[event].filter(function (f) { return f !== fn; });
    },
    // AI through Fidune (alpha, off by default): {class, messages, system?, max_out?, ref?, conversation?} -> {text,
    // class, units, credits, price_version}, the cost exactly as Fidune's gateway reports it. No key or address here.
    ai: Object.freeze({
      text: function (o) {
        var a = {};
        Object.keys(o || {}).forEach(function (k) { a[k] = o[k]; });
        if (a.ref === undefined) a.ref = ref();
        return send("ai_text", a, AI_TIMEOUT);
      }
    })
  };
  Object.keys(OPS).forEach(function (method) {
    var name = OPS[method];
    api[method] = function (arg) {
      if (name === "finish") return send(name, { moves: arg || [] });
      if (name === "save") return send(name, { data: arg === undefined ? null : arg });
      if (name === "vote") return send(name, { option: arg });
      if (name.indexOf("open_") === 0) return send(name, { id: arg });
      return send(name, {});
    };
  });
  g.Fidune = Object.freeze(api);
})(globalThis);
