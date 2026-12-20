// A house opens experiences of its Space and nothing else (SPC-24). Each item names an experience id.
document.querySelectorAll(".item").forEach((item) => {
  item.addEventListener("click", () => {
    item.blur();
  });
});
