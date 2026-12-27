(() => {
  const directory = document.querySelector(".kd-directory");
  if (!directory) return;

  const input = directory.querySelector("#kd-plugin-query");
  const search = directory.querySelector(".kd-directory-search");
  const status = directory.querySelector(".kd-directory-status");
  const filters = directory.querySelector(".kd-directory-filters");
  const buttons = [...filters.querySelectorAll("[data-kd-filter]")];
  const empty = directory.querySelector(".kd-directory-empty");
  const normalize = (text) =>
    text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[-_/]/g, " ");
  const cards = [...directory.querySelectorAll(".kd-plugin-card")].map((element) => ({
    element,
    terms: normalize(element.dataset.kdSearch),
    categories: element.dataset.kdCategory.split(" "),
  }));
  let category = "";

  function update() {
    const words = normalize(input.value).trim().split(/\s+/).filter(Boolean);
    let count = 0;

    for (const card of cards) {
      const matchesCategory = !category || card.categories.includes(category);
      const matchesSearch = words.every((word) => card.terms.includes(word));
      card.element.hidden = !(matchesCategory && matchesSearch);
      if (!card.element.hidden) count += 1;
    }

    const message = `${count} ${count === 1 ? "plugin" : "plugins"}`;
    if (status.textContent !== message) status.textContent = message;
    empty.hidden = count !== 0;
  }

  function select(button) {
    category = button.dataset.kdFilter;
    for (const item of buttons) {
      item.setAttribute("aria-pressed", String(item === button));
    }
    update();
  }

  input.addEventListener("input", update);
  filters.addEventListener("click", (event) => {
    const button = event.target.closest("[data-kd-filter]");
    if (button) select(button);
  });
  empty.querySelector("[data-kd-reset]").addEventListener("click", () => {
    input.value = "";
    input.focus();
    select(buttons[0]);
  });

  update();
  search.hidden = false;
  filters.hidden = false;
})();
