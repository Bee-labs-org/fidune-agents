// Reaction tap: five rounds; each round's time in milliseconds is a move {set: "/data/rN", value}. The score is
// never computed here for the board: the server replays the moves with the experience's scoring formula (D-27).
const ROUNDS = 5;
const pad = document.getElementById("pad");
const say = document.getElementById("say");
const scoreLine = document.getElementById("score");
let round = 0;
let shownAt = 0;
let timer = null;
let moves = [];

function wait(ms) {
  return new Promise((resolve) => { timer = window.setTimeout(resolve, ms); });
}

async function nextRound(seed) {
  pad.className = "pad ready";
  pad.textContent = "Wait…";
  await wait(900 + ((seed * (round + 7)) % 1600));
  pad.className = "pad go";
  pad.textContent = "Tap!";
  shownAt = performance.now();
}

function finishLocal() {
  const total = moves.reduce((s, m) => s + m.value, 0);
  scoreLine.textContent = `Average ${Math.round(total / moves.length)} ms`;
  pad.className = "pad wait";
  pad.textContent = "Again";
}

pad.addEventListener("click", async () => {
  if (pad.classList.contains("go")) {
    const ms = Math.min(2000, Math.max(100, Math.round(performance.now() - shownAt)));
    round += 1;
    moves.push({ set: `/data/r${round}`, value: ms });
    say.textContent = `Round ${round}: ${ms} ms`;
    if (round < ROUNDS) return nextRound(7);
    return finishLocal();
  }
  if (pad.classList.contains("ready")) return;  // too early: wait for green
  round = 0;
  moves = [];
  scoreLine.textContent = "";
  return nextRound(7);
});
