// A Fidune house template (spec/space-sdk.md "Houses"): items from place.js on a 4 x 6 grid of slots; a tap opens
// the item's experience through the SDK, the only thing a house may ask for (SPC-24). No timers; on pause the
// scene's animations stop.
import place from "./place.js";

const scene = document.getElementById("scene");
const COLUMNS = 4;

for (const item of place.items) {
  const button = document.createElement("button");
  button.className = "item";
  button.textContent = item.label;
  button.style.gridColumn = String(((item.slot - 1) % COLUMNS) + 1);
  button.style.gridRow = String(Math.floor((item.slot - 1) / COLUMNS) + 1);
  button.addEventListener("click", () => {
    Fidune.openExperience(item.experience).catch(() => button.classList.add("unavailable"));
  });
  scene.appendChild(button);
}

Fidune.on("pause", () => document.body.classList.add("paused"));
Fidune.on("resume", () => document.body.classList.remove("paused"));
Fidune.ready().catch(() => document.body.classList.add("offline"));
