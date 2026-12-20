// A house opens experiences of its Space and nothing else (SPC-24): each item names an experience id and a tap
// asks Fidune to open it. No timers; animations stop on pause.
document.querySelectorAll(".item").forEach((item) => {
  item.addEventListener("click", () => {
    Fidune.openExperience(item.dataset.experience).catch(() => item.classList.add("unavailable"));
  });
});
Fidune.on("pause", () => document.body.classList.add("paused"));
Fidune.on("resume", () => document.body.classList.remove("paused"));
Fidune.ready().catch(() => {});
