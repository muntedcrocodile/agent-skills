// Tick off ingredients and steps, keep the screen awake, and filter the index.
(() => {
  const store = {
    get(key) { try { return JSON.parse(localStorage.getItem(key) || "null"); } catch { return null; } },
    set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private mode */ } },
  };

  const search = document.getElementById("search");
  if (search) {
    const cards = [...document.querySelectorAll(".card")];
    const empty = document.getElementById("empty");
    search.addEventListener("input", () => {
      const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
      let shown = 0;
      for (const card of cards) {
        const match = words.every((w) => card.dataset.search.includes(w));
        card.hidden = !match;
        shown += match;
      }
      empty.hidden = shown > 0;
    });
    return;
  }

  const slug = document.body.dataset.slug;
  const key = `recipe-ticks:${slug}`;
  const boxes = [...document.querySelectorAll(".ing-list input[type=checkbox]")];
  const steps = [...document.querySelectorAll(".steps > li")];
  const saved = store.get(key) || { ing: [], steps: [] };

  const save = () => store.set(key, {
    ing: boxes.map((b, i) => (b.checked ? i : -1)).filter((i) => i >= 0),
    steps: steps.map((s, i) => (s.classList.contains("done") ? i : -1)).filter((i) => i >= 0),
  });

  boxes.forEach((box, i) => {
    box.checked = saved.ing.includes(i);
    box.addEventListener("change", save);
  });
  steps.forEach((step, i) => {
    step.classList.toggle("done", saved.steps.includes(i));
    step.tabIndex = 0;
    step.setAttribute("role", "button");
    const toggle = () => { step.classList.toggle("done"); step.setAttribute("aria-pressed", step.classList.contains("done")); save(); };
    step.setAttribute("aria-pressed", step.classList.contains("done"));
    step.addEventListener("click", (event) => { if (!event.target.closest("a")) toggle(); });
    step.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); toggle(); }
    });
  });
  document.getElementById("reset").addEventListener("click", () => {
    boxes.forEach((b) => { b.checked = false; });
    steps.forEach((s) => { s.classList.remove("done"); s.setAttribute("aria-pressed", "false"); });
    save();
  });

  const wake = document.getElementById("wake");
  if ("wakeLock" in navigator) {
    let lock = null;
    wake.hidden = false;
    const request = async () => {
      try {
        lock = await navigator.wakeLock.request("screen");
        lock.addEventListener("release", () => { if (!document.hidden) update(false); });
        update(true);
      } catch { update(false); }
    };
    const update = (on) => { wake.setAttribute("aria-pressed", on); wake.textContent = on ? "Screen stays on" : "Keep screen on"; if (!on) lock = null; };
    wake.addEventListener("click", () => (lock ? lock.release() : request()));
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && wake.getAttribute("aria-pressed") === "true") request();
    });
  }
})();
