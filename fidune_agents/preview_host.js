// The preview's host page (spec/space-sdk.md "Local preview"): frames the bundle from its own origin, answers its
// messages with the mock host (preview_mock.js) and reports every refusal to the preview server, which prints it.
(function () {
  "use strict";
  var cfg = JSON.parse(document.getElementById("cfg").textContent);
  var SIZES = { se: [375, 667], "pro-max": [440, 956] };
  var frame = document.getElementById("frame");
  var logBox = document.getElementById("log");
  var host = FiduneMockHost.makeHost(cfg);

  function log(line, report) {
    logBox.textContent += line + "\n";
    if (report) {
      var x = new XMLHttpRequest();  // the host page is Fidune's (same origin as the preview server), not the bundle
      x.open("POST", "/__log");
      x.setRequestHeader("Content-Type", "application/json");
      x.send(JSON.stringify(report));
    }
  }

  function size(device) {
    var s = SIZES[device] || SIZES.se;
    frame.width = s[0];
    frame.height = s[1];
  }

  function event(name) {
    if (name === "pause") host.pause(); else host.resume();
    frame.contentWindow.postMessage({ fidune: "1", event: name }, cfg.frameOrigin);
    log("event " + name);
  }

  window.addEventListener("message", function (e) {
    if (e.source !== frame.contentWindow || e.origin !== cfg.frameOrigin) return;  // only the bundle's frame
    var msg = e.data;
    var reply = host.handle(msg);
    if (!reply) return log("ignored a message that is not an SDK message");
    var op = msg && typeof msg.op === "string" ? msg.op : "?";
    if (reply.ok) {
      log("ok " + op + (op.indexOf("open_") === 0 ? " -> the app would open " + msg.args.id : ""));
    } else {
      log("REFUSED " + op + " " + reply.err + " " + (host.lastRule || ""), { op: op, err: reply.err, rule: host.lastRule });
    }
    frame.contentWindow.postMessage(reply, cfg.frameOrigin);
  });

  document.getElementById("device").value = cfg.device;
  document.getElementById("device").addEventListener("change", function (e) { size(e.target.value); });
  document.getElementById("pause").addEventListener("click", function () { event("pause"); });
  document.getElementById("resume").addEventListener("click", function () { event("resume"); });
  document.getElementById("reload").addEventListener("click", function () { location.reload(); });
  document.addEventListener("visibilitychange", function () { event(document.hidden ? "pause" : "resume"); });
  size(cfg.device);
  frame.src = cfg.frameOrigin + "/" + cfg.entry;
  log("profile " + cfg.profile + ", kind " + cfg.kind + ", services " + (cfg.services.join(", ") || "none"));
})();
