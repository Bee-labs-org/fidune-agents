// Quick quiz, a friend challenge: five questions; each answer is a move {set: "/data/qN", value: <option index>}.
// The game never sends a score: Fidune.finish(moves) posts the moves and the server replays them with the
// experience's scoring formula (D-27). Replace the questions with your own, and the answers in the entry's content.
const QUESTIONS = [
  { prompt: "Which planet is closest to the Sun?", options: ["Mercury", "Venus", "Mars"] },
  { prompt: "How many days are in a leap year?", options: ["365", "366", "364"] },
  { prompt: "What do honeybees make?", options: ["Honey", "Silk", "Wax paper"] },
  { prompt: "How many sides does a hexagon have?", options: ["Five", "Six", "Eight"] },
  { prompt: "Which of these is a primary colour of light?", options: ["Green", "Brown", "Pink"] },
];
const question = document.getElementById("question");
const options = document.getElementById("options");
const status = document.getElementById("status");
const start = document.getElementById("start");
const challenge = document.getElementById("challenge");
let moves = [];
let index = 0;
let playing = false;

function show() {
  const q = QUESTIONS[index];
  question.textContent = `${index + 1} of ${QUESTIONS.length}: ${q.prompt}`;
  options.replaceChildren(...q.options.map((label, k) => {
    const b = document.createElement("button");
    b.className = "option";
    b.textContent = label;
    b.addEventListener("click", () => answer(k));
    return b;
  }));
}

function answer(k) {
  if (!playing) return;
  index += 1;
  moves.push({ set: `/data/q${index}`, value: k });
  return index < QUESTIONS.length ? show() : finish();
}

async function finish() {
  playing = false;
  options.replaceChildren();
  question.textContent = "Done.";
  start.textContent = "Play again";
  start.hidden = false;
  try {
    const result = await Fidune.finish(moves);
    status.textContent = result.score === null ? "Saved" : `You got ${result.score} of ${QUESTIONS.length} (for fun)`;
    challenge.hidden = false;
  } catch (e) {
    status.textContent = e.code === "budget" ? "That's enough rounds for now" : "Could not save this round";
  }
}

async function begin() {
  try {
    await Fidune.start();
  } catch (e) {
    status.textContent = e.code === "budget" ? "Try again a little later" : "Offline: play again soon";
    return;
  }
  moves = [];
  index = 0;
  playing = true;
  status.textContent = "";
  start.hidden = true;
  challenge.hidden = true;
  show();
}

start.addEventListener("click", begin);
challenge.addEventListener("click", () => {
  // Fidune shows its own sheet; the person may decline (`cancelled`): do nothing then, never ask again in a loop.
  Fidune.challenge().catch(() => {});
});
Fidune.on("pause", () => { status.textContent = "Paused"; });
Fidune.on("resume", () => { status.textContent = ""; });
Fidune.ready().then((info) => {
  if (info.best !== null) status.textContent = `Your best: ${info.best} of ${QUESTIONS.length}`;
}).catch(() => {});
