// A local tool: no gameplay request. The last tip percentage is kept with Fidune.save (the `progress` service,
// encrypted by the app), never in browser storage.
const ids = ["bill", "tip", "people"];
const each = document.getElementById("each");

function update() {
  const [bill, tip, people] = ids.map((id) => Number(document.getElementById(id).value) || 0);
  const share = people >= 1 ? (bill * (1 + tip / 100)) / people : 0;
  each.textContent = share.toFixed(2);
}

ids.forEach((id) => document.getElementById(id).addEventListener("input", update));
document.getElementById("tip").addEventListener("change", (e) => {
  Fidune.save({ tip: Number(e.target.value) || 0 }).catch(() => {});
});

Fidune.ready()
  .then(() => Fidune.load())
  .then((saved) => {
    if (saved.data && typeof saved.data.tip === "number") document.getElementById("tip").value = saved.data.tip;
    update();
  })
  .catch(update);
update();
