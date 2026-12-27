// The template-experience preview page (fidune_agents/experience_preview.py). It runs in the frame origin under the
// player's CSP and has no network: it asks its parent, the preview's host page, for two things only:
//   - Space services, as SDK messages {fidune: "1", id, op, args} (spec/space-sdk.md), answered by the mock host;
//   - the attempt, as {fidune_preview: "play", seq, body}: the host page has the preview server run the reference
//     player (play.py) on every move so far and answers {fidune_preview: "model", seq, answer}.
// Everything is drawn with textContent and createElement only: no creator text is ever parsed as HTML.
(function () {
  "use strict";
  var HOST = document.body.getAttribute("data-host");
  var app = document.getElementById("app");
  var nextId = 0, seq = 0, pending = {}, wantSeq = 0;
  var moves = [], saved = null, joined = false, shared = {}, services = [], profile = "local";
  var finishSent = false, lastSave = 0, saveTimer = null, lastAnswer = null, template = null, options = null;
  var SAVE_EVERY_MS = 10000;  // the mock host (and the app) take one save per 10 s

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }

  function sdk(op, args) {
    return new Promise(function (resolve) {
      nextId += 1;
      pending["s" + nextId] = resolve;
      window.parent.postMessage({ fidune: "1", id: nextId, op: op, args: args || {} }, HOST);
    });
  }

  window.addEventListener("message", function (e) {
    if (e.source !== window.parent || e.origin !== HOST) return;
    var m = e.data;
    if (m && m.fidune === "1" && typeof m.re === "number" && pending["s" + m.re]) {
      var r = pending["s" + m.re];
      delete pending["s" + m.re];
      r(m);
    } else if (m && m.fidune_preview === "model" && typeof m.seq === "number") {
      if (m.seq === wantSeq) answered(m.answer);  // an older answer is stale: a newer move is on its way
    } else if (m && m.fidune === "1" && typeof m.event === "string") {
      // pause / resume from the host bar: nothing to do here; a paused host refuses calls (SPC-09.pause)
    }
  });

  function runPlay() {
    seq += 1;
    wantSeq = seq;
    window.parent.postMessage({ fidune_preview: "play", seq: seq,
                                body: { moves: moves, joined: joined, shared: shared, saved: saved } }, HOST);
  }

  function move(fid, value) {
    if (moves.length >= 200) return problem("The preview keeps at most 200 moves (play.MAX_MOVES); reload to start again.");
    moves.push({ set: "/data/" + fid, value: value });
    runPlay();
  }

  function problem(text) {
    var p = el("p", "error", text);
    app.insertBefore(p, app.firstChild);
  }

  function has(svc) { return services.indexOf(svc) >= 0; }

  function saveProgress(personal) {
    if (!has("progress") || !moves.length || !personal || !Object.keys(personal).length) return;  // nothing changed yet
    var wait = lastSave + SAVE_EVERY_MS - Date.now();
    if (saveTimer) clearTimeout(saveTimer);
    saveTimer = setTimeout(function () {
      saveTimer = null;
      lastSave = Date.now();
      sdk("save", { data: personal });
    }, Math.max(0, wait));
  }

  function answered(a) {
    if (!a || a.error) return draw(null, a ? "[" + a.error + "] " + a.message : "no answer");
    lastAnswer = a;
    template = a.view.template;
    saveProgress(a.personal);
    if (a.result.finished && !finishSent && has("attempts")) {
      finishSent = true;
      sdk("finish", { moves: moves }).then(function () {
        return has("rankings") ? refreshBoard() : null;
      }).then(function () { draw(lastAnswer); });
    }
    draw(a);
  }

  function refreshBoard() {
    return sdk("board").then(function (r) {
      if (r.ok) shared.board = { rows: r.value.rows, you: r.value.you, joined: true };
    });
  }

  function optionList(v) {
    if (!Array.isArray(v)) return [];
    return v.map(function (o) {
      if (o && typeof o === "object") return { id: String(o.id), label: String(o.label !== undefined ? o.label : o.id) };
      return { id: String(o), label: String(o) };
    });
  }

  function fieldInput(f) {
    var box = el("div", "field");
    box.appendChild(el("label", "label", f.label));
    if (!f.input) {
      box.appendChild(el("div", null, f.value === null || f.value === undefined ? "—" : JSON.stringify(f.value)));
      return box;
    }
    if (f.type === "bool") {
      var cb = el("input");
      cb.type = "checkbox";
      cb.checked = f.value === true;
      cb.addEventListener("change", function () { move(f.id, cb.checked); });
      box.appendChild(cb);
      return box;
    }
    if (f.type === "list") {
      var list = Array.isArray(f.value) ? f.value : [];
      var ul = el("ul");
      list.forEach(function (x) {
        ul.appendChild(el("li", null, x && typeof x === "object" ? Object.keys(x).map(function (k) { return x[k]; }).join(" · ") : x));
      });
      box.appendChild(ul);
      var planner = template === "planner";
      var d = el("input"); d.type = "date";
      var t = el("input"); t.type = "text"; t.placeholder = planner ? "What is planned" : "Add an item";
      var add = el("button", null, "Add");
      add.addEventListener("click", function () {
        if (!t.value.trim()) return;
        move(f.id, list.concat([planner ? { date: d.value, text: t.value } : t.value]));
      });
      if (planner) box.appendChild(d);
      box.appendChild(t);
      box.appendChild(add);
      return box;
    }
    var input = el(f.type === "string" ? "textarea" : "input");
    if (f.type === "number") { input.type = "number"; input.step = "any"; }
    if (f.type === "date") input.type = "date";
    if (f.min !== null && f.min !== undefined) input.min = f.min;
    if (f.max !== null && f.max !== undefined) input.max = f.max;
    if (f.value !== null && f.value !== undefined) input.value = f.value;
    input.addEventListener("change", function () {
      if (f.type === "number") {
        var n = Number(input.value);
        if (input.value === "" || !isFinite(n)) return;
        move(f.id, n);
      } else {
        move(f.id, input.value);
      }
    });
    box.appendChild(input);
    return box;
  }

  function slotText(v) {
    if (v === null || v === undefined) return "—";
    return typeof v === "object" ? JSON.stringify(v) : String(v);
  }

  var DRAW = {
    form: function (it, box) {
      if (it.slots.title) box.appendChild(el("strong", null, it.slots.title));
      if (it.slots.intro) box.appendChild(el("p", "note", it.slots.intro));
      it.fields.forEach(function (f) { box.appendChild(fieldInput(f)); });
    },
    stat_tile: function (it, box) {
      if (it.slots.label !== undefined) box.appendChild(el("div", "label", slotText(it.slots.label)));
      if ("value" in it.slots) {
        var v = slotText(it.slots.value) + (it.slots.of !== undefined && it.slots.of !== null ? " of " + it.slots.of : "");
        box.appendChild(el("div", "value", v));
      }
    },
    progress: function (it, box) {
      box.appendChild(el("div", "label", slotText(it.slots.label)));
      var p = el("progress");
      p.max = 1;
      p.value = typeof it.slots.value === "number" ? it.slots.value : 0;
      box.appendChild(p);
    },
    choice_chips: function (it, box) {
      if (it.slots.prompt) box.appendChild(el("div", null, it.slots.prompt));
      var f = it.fields[0], chips = el("div", "chips");
      optionList(it.slots.options).forEach(function (o, i) {
        var b = el("button", null, o.label);
        b.setAttribute("aria-pressed", f && f.value === o.id ? "true" : "false");
        b.disabled = !f || !f.input;
        b.addEventListener("click", function () {
          move(f.id, o.id);
          if (template === "poll" && has("vote")) {
            sdk("vote", { option: i }).then(function (r) {
              if (r.ok) { shared.votes = { counts: null, total: null, mine: i }; runPlay(); }
            });
          }
        });
        chips.appendChild(b);
      });
      box.appendChild(chips);
    },
    button: function (it, box) {
      var f = it.fields[0], b = el("button", null, slotText(it.slots.label));
      b.disabled = !f || !f.input || f.value === true;
      b.addEventListener("click", function () { move(f.id, true); });
      box.appendChild(b);
    },
    check_in: function (it, box) {
      if (it.slots.prompt) box.appendChild(el("div", null, it.slots.prompt));
      var f = it.fields[0], b = el("button", null, slotText(it.slots.label || "Check in"));
      b.disabled = !f || !f.input || f.value === true;
      b.addEventListener("click", function () {
        var first = has("checkin") && !joined ? sdk("join").then(function (r) {
          if (r.ok) { joined = true; shared.checkins = r.value.checkins; }
        }) : Promise.resolve();
        first.then(function () {
          return has("checkin") && joined ? sdk("checkin").then(function (r) {
            if (r.ok) shared.checkins = r.value.checkins;
          }) : null;
        }).then(function () { move(f.id, true); });
      });
      box.appendChild(b);
    },
    chart: function (it, box) {
      box.appendChild(el("strong", null, slotText(it.slots.title)));
      var pts = Array.isArray(it.slots.points) ? it.slots.points : [];
      var nums = pts.map(function (p) { return p && typeof p.value === "number" ? p.value : 0; });
      var top = Math.max.apply(null, nums.concat([1]));
      var bar = el("div", "bar");
      pts.forEach(function (p, i) {
        var d = el("div");
        d.style.height = Math.round(100 * nums[i] / top) + "%";
        d.title = (p && p.x !== undefined ? p.x : i) + ": " + nums[i];
        bar.appendChild(d);
      });
      box.appendChild(bar);
      if (it.slots.as_of) box.appendChild(el("div", "note", "As of " + it.slots.as_of));
    },
    leaderboard: function (it, box) {
      box.appendChild(el("strong", null, "Rankings (mock rows)"));
      var rows = Array.isArray(it.slots.rows) ? it.slots.rows : [];
      var ol = el("ol");
      rows.forEach(function (r) { ol.appendChild(el("li", null, r.alias + " — " + r.score)); });
      box.appendChild(rows.length ? ol : el("div", "note", "No rows yet"));
    }
  };

  function draw(a, error) {
    app.textContent = "";
    if (error) { app.appendChild(el("p", "error", error)); return; }
    var v = a.view;
    app.appendChild(el("h1", null, v.name));
    if (v.title) app.appendChild(el("h2", null, v.title));
    v.items.forEach(function (it) {
      if (it.hidden) return;
      var box = el("section", "item");
      box.setAttribute("data-c", it.c);
      (DRAW[it.c] || function (x, b) { b.appendChild(el("div", "note", x.c + ": shown in the app")); })(it, box);
      app.appendChild(box);
    });
    if (v.media.length) {
      var ul = el("ul");
      v.media.forEach(function (m) { ul.appendChild(el("li", null, m.title + " (" + m.provider + " " + m.kind + ")")); });
      var box = el("section", "item");
      box.appendChild(el("div", "label", "Media (a card each on the device; nothing is loaded here)"));
      box.appendChild(ul);
      app.appendChild(box);
    }
    if (a.result.finished) {
      var line = "Finished" + (a.result.score !== null ? ": score " + a.result.score : "");
      app.appendChild(el("p", "done", line));
    }
    if (has("share")) {
      var s = el("button", null, "Share");
      s.addEventListener("click", function () { sdk("share"); });
      app.appendChild(s);
    }
    var ignored = a.events.filter(function (e) { return e.type === "ignored"; });
    if (ignored.length) {
      app.appendChild(el("p", "note", "Ignored: " + ignored.map(function (e) { return e.reason; }).join(", ")));
    }
  }

  sdk("ready").then(function (r) {
    if (r.ok) profile = r.value.profile;
    services = JSON.parse(document.body.getAttribute("data-services") || "[]");
    return has("progress") ? sdk("load").then(function (l) { if (l.ok) saved = l.value.data; }) : null;
  }).then(function () {
    if (!has("attempts")) return null;
    return sdk("start").then(function () { return sdk("best"); }).then(function (b) {
      if (b.ok) shared.best = b.value.best;
      return has("rankings") ? refreshBoard() : null;
    });
  }).then(runPlay);
})();
