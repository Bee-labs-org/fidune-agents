// A local tool: nothing leaves the frame. Each person's share of the bill plus tip, to the cent.
const ids = ["bill", "tip", "people"];
const each = document.getElementById("each");

function update() {
  const [bill, tip, people] = ids.map((id) => Number(document.getElementById(id).value) || 0);
  const share = people >= 1 ? (bill * (1 + tip / 100)) / people : 0;
  each.textContent = share.toFixed(2);
}

ids.forEach((id) => document.getElementById(id).addEventListener("input", update));
update();
