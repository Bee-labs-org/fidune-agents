// `preview --try` (B159, BRD-STU SPC-57: "it opens the game under the player's rules and says what won't work").
// The preview serves this file first in the entry's <head>, from the bundle's own origin, only in --try. It never
// changes what the game does: it notes click listeners, errors, and after the start the buttons nothing listens
// to, and posts each finding to the host page ({fidune_probe: {kind, text}}), which prints it.
(function () {
  "use strict";
  var host = document.currentScript && document.currentScript.getAttribute("data-host");
  var seen = {};
  function report(kind, text) {
    var key = kind + " " + text;
    if (seen[key]) return;
    seen[key] = true;
    try { parent.postMessage({ fidune_probe: { kind: kind, text: String(text).slice(0, 200) } }, host || "*"); } catch (e) { /* no host */ }
  }
  var CLICKS = { click: 1, pointerdown: 1, pointerup: 1, mousedown: 1, mouseup: 1, touchstart: 1, touchend: 1 };
  var listened = new WeakSet();
  var add = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function (type, fn, opts) {
    if (CLICKS[type]) { try { listened.add(this); } catch (e) { /* not an object */ } }
    return add.call(this, type, fn, opts);
  };
  ["onclick", "onpointerdown", "onpointerup", "onmousedown", "onmouseup", "ontouchstart", "ontouchend"].forEach(function (name) {
    [HTMLElement.prototype, Document.prototype, Window.prototype].forEach(function (proto) {
      var d = Object.getOwnPropertyDescriptor(proto, name);
      if (!d || !d.set) return;
      Object.defineProperty(proto, name, { configurable: true, enumerable: d.enumerable, get: d.get,
        set: function (v) { if (v) listened.add(this); return d.set.call(this, v); } });
    });
  });
  window.addEventListener("error", function (e) {
    var where = e.filename ? " (" + String(e.filename).replace(location.origin + "/", "") + ":" + e.lineno + ")" : "";
    report("error", (e.message || "an error") + where);
  });
  window.addEventListener("unhandledrejection", function (e) {
    report("error", "a promise failed: " + (e.reason && e.reason.message ? e.reason.message : String(e.reason)));
  });
  function label(el) {
    var t = (el.getAttribute("aria-label") || el.textContent || el.value || el.id || el.tagName).replace(/\s+/g, " ").trim();
    return t.slice(0, 60) || el.tagName.toLowerCase();
  }
  function heard(el) {
    for (var n = el; n; n = n.parentNode) {
      if (listened.has(n)) return true;
      if (n.tagName === "FORM" && el.type === "submit") return true;
    }
    return listened.has(window);
  }
  function deadButtons() {
    var all = document.querySelectorAll("button, [role=button], input[type=button], input[type=submit]");
    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (el.disabled || el.getClientRects().length === 0) continue;
      if (!heard(el)) report("dead_button", "'" + label(el) + "': nothing listens to it, so a tap does nothing");
    }
  }
  window.addEventListener("load", function () { setTimeout(deadButtons, 1500); });
})();
