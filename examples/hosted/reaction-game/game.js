// Reaction tap: five rounds; each round's time in milliseconds is a move {set: "/data/rN", value}. The game never
// sends a score: Fidune.finish(moves) posts the moves and the server replays them with the experience's scoring
// formula (D-27), then answers the score and the best.
const ROUNDS = 5;
const pad = document.getElementById("pad");
const say = document.getElementById("say");
const scoreLine = document.getElementById("score");
let round = 0;
let shownAt = 0;
let seed = 7;
let moves = [];
let playing = false;

function wait(ms) {
  return new Promise((resolve) => { window.setTimeout(resolve, ms); });
}

async function nextRound() {
  pad.className = "pad ready";
  pad.textContent = "Wait…";
  await wait(900 + ((seed * (round + 7)) % 1600));
  if (!playing) return;
  pad.className = "pad go";
  pad.textContent = "Tap!";
  shownAt = performance.now();
}

async function finish() {
  playing = false;
  pad.className = "pad wait";
  pad.textContent = "Again";
  try {
    const result = await Fidune.finish(moves);
    scoreLine.textContent = result.score === null ? "Saved" : `Score ${result.score} (for fun)`;
  } catch (e) {
    scoreLine.textContent = e.code === "budget" ? "That's enough rounds for now" : "Could not save this round";
  }
}

async function begin() {
  try {
    const attempt = await Fidune.start();
    seed = attempt.seed || 7;
  } catch (e) {
    scoreLine.textContent = e.code === "budget" ? "Try again a little later" : "Offline: play again soon";
    return;
  }
  round = 0;
  moves = [];
  playing = true;
  scoreLine.textContent = "";
  nextRound();
}

pad.addEventListener("click", () => {
  if (pad.classList.contains("go")) {
    const ms = Math.min(2000, Math.max(100, Math.round(performance.now() - shownAt)));
    round += 1;
    moves.push({ set: `/data/r${round}`, value: ms });
    say.textContent = `Round ${round}: ${ms} ms`;
    return round < ROUNDS ? nextRound() : finish();
  }
  if (playing) return;  // too early: wait for green
  return begin();
});

Fidune.on("pause", () => { playing = false; pad.className = "pad wait"; pad.textContent = "Paused"; });
Fidune.ready().then((info) => {
  if (info.best !== null) say.textContent += ` Your best: ${info.best}.`;
}).catch(() => {});
