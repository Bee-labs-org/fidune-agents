// Fidune Space SDK v1 client (spec/space-sdk.md). Copy this file into your bundle; it loads nothing else.
// Each method sends one typed message to the Fidune host page and returns a promise. Apache-2.0.
(function (g) {
  "use strict";
  var V = "1";
  var TIMEOUT = 10000;
  var OPS = {
    ready: "ready", start: "start", finish: "finish", best: "best", board: "board", save: "save", load: "load",
    join: "join", checkin: "checkin", vote: "vote", share: "share", challenge: "challenge",
    openAgent: "open_agent", openBooking: "open_booking", openExperience: "open_experience"
  };
  var next = 1;
  // A Map and a null-prototype object: a reply's `re` or an event name never reaches Object.prototype.
  var waiting = new Map();
  var listeners = Object.create(null);
  listeners.pause = [];
  listeners.resume = [];

  function fail(code) {
    var e = new Error("Fidune SDK: " + code);
    e.code = code;
    return e;
  }

  function send(name, args) {
    return new Promise(function (resolve, reject) {
      var id = next++;
      var timer = g.setTimeout(function () {
        waiting.delete(id);
        reject(fail("offline"));
      }, TIMEOUT);
      waiting.set(id, { resolve: resolve, reject: reject, timer: timer });
      var msg = { fidune: V, id: id, args: args || {} };
      msg["op"] = name;
      g.parent.postMessage(msg, "*");
    });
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
    else w.reject(fail(typeof d.err === "string" ? d.err : "bad_args"));
  });

  var api = {
    version: V,
    on: function (event, fn) {
      if (!listeners[event]) throw fail("bad_args");
      listeners[event].push(fn);
    },
    off: function (event, fn) {
      if (listeners[event]) listeners[event] = listeners[event].filter(function (f) { return f !== fn; });
    }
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
