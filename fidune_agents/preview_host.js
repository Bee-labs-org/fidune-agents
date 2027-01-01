// The preview's host page (spec/space-sdk.md "Local preview"): frames the bundle from its own origin, answers its
// messages with the mock host (preview_mock.js) and reports every refusal to the preview server, which prints it.
(function () {
  "use strict";
  var cfg = JSON.parse(document.getElementById("cfg").textContent);
  var SIZES = { se: [375, 667], "pro-max": [440, 956] };
  var frame = document.getElementById("frame");
  var logBox = document.getElementById("log");
  // The sandbox (preview_host.html) keeps scripts and the frame's own origin (another port, so never this page's);
  // no forms, pop-ups, top navigation or downloads. Sheets the person confirms (spec/space-sdk.md): window.confirm.
  var paused = false;
  var REPLY_MS = 150;
  var host = FiduneMockHost.makeHost(Object.assign({}, cfg, {
    confirm: function (op, args) {
      return window.confirm(op === "share" ? "The game asks to share. Share?" : "The game asks to open " + args.id + ". Open?");
    }
  }));

  function log(line, report) {
    logBox.textContent += line + "\n";
    if (report) {
      var x = new XMLHttpRequest();  // the host page is Fidune's (same origin as the preview server), not the bundle
      x.open("POST", "/__log");
      x.setRequestHeader("Content-Type", "application/json");
      x.send(JSON.stringify(report));
    }
  }

  // A template experience asks the preview server to run the reference player on every move so far; the answer
  // goes back to the frame as it came (the frame draws it with textContent only).
  function play(msg) {
    var x = new XMLHttpRequest();
    x.open("POST", "/__play");
    x.setRequestHeader("Content-Type", "application/json");
    x.onload = function () {
      var answer;
      try { answer = JSON.parse(x.responseText); } catch (err) { answer = { error: "preview", message: "no answer" }; }
      if (answer.error) log("REFUSED play [" + answer.error + "] " + answer.message);
      else log("play: " + msg.body.moves.length + " move(s), step " + answer.view.step + (answer.result.finished ? ", finished" : ""));
      frame.contentWindow.postMessage({ fidune_preview: "model", seq: msg.seq, answer: answer }, cfg.frameOrigin);
    };
    x.send(JSON.stringify(msg.body));
  }

  function size(device) {
    var s = SIZES[device] || SIZES.se;
    frame.width = s[0];
    frame.height = s[1];
  }

  function event(name) {
    paused = name === "pause";
    if (paused) host.pause(); else host.resume();
    frame.contentWindow.postMessage({ fidune: "1", event: name }, cfg.frameOrigin);
    log("event " + name);
  }

  window.addEventListener("message", function (e) {
    if (e.source !== frame.contentWindow || e.origin !== cfg.frameOrigin) return;  // only the bundle's frame
    var msg = e.data;
    if (cfg.probe && msg && msg.fidune_probe && typeof msg.fidune_probe.kind === "string") {
      // preview --try (B159 SPC-57): what the probe in the frame found, printed by the preview server.
      return log("try " + msg.fidune_probe.kind + " " + msg.fidune_probe.text,
                 { probe: msg.fidune_probe.kind, text: String(msg.fidune_probe.text).slice(0, 200) });
    }
    if (cfg.kind === "experience" && msg && msg.fidune_preview === "play" && typeof msg.seq === "number") {
      return play(msg);  // a template experience: the preview server plays the attempt (experience_preview.py)
    }
    var reply = host.handle(msg, { hold: true });
    if (!reply) return log("ignored a message that is not an SDK message");
    var op = msg && typeof msg.op === "string" ? msg.op : "?";
    if (reply.ok) {
      log("ok " + op + (op.indexOf("open_") === 0 ? " -> the app would open " + msg.args.id : ""));
      // AG-4: the phone answers after the plane, and a second call of an operation still running is `budget`. The
      // preview answers after REPLY_MS too, so a game that sends one before awaiting the other sees it here first.
      return setTimeout(function () {
        host.done(op);
        frame.contentWindow.postMessage(reply, cfg.frameOrigin);
      }, REPLY_MS);
    }
    log("REFUSED " + op + " " + reply.err + " " + (host.lastRule || ""), { op: op, err: reply.err, rule: host.lastRule });
    frame.contentWindow.postMessage(reply, cfg.frameOrigin);
  });

  document.getElementById("device").value = cfg.device;
  document.getElementById("device").addEventListener("change", function (e) { size(e.target.value); });
  document.getElementById("pause").addEventListener("click", function () { event("pause"); });
  document.getElementById("resume").addEventListener("click", function () { event("resume"); });
  document.getElementById("reload").addEventListener("click", function () { location.reload(); });
  document.addEventListener("visibilitychange", function () { event(document.hidden ? "pause" : "resume"); });
  // Every document the frame loads (a reload, a link inside the bundle) starts with new ids and session state.
  frame.addEventListener("load", function () {
    host.load();
    log("frame loaded: ids and session state start again");
    if (paused) event("pause");
  });
  size(cfg.device);
  frame.src = cfg.frameOrigin + "/" + cfg.entry;
  log("profile " + cfg.profile + ", kind " + cfg.kind + ", services " + (cfg.services.join(", ") || "none"));
})();
