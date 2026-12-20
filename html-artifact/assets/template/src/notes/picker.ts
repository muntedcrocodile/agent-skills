import { anchorFor, targetFor } from "./anchors";
import type { Anchor } from "./model";

export function startPicking(
  root: Element,
  highlight: (element: Element | null) => void,
  capture: (anchor: Anchor) => void,
  cancel: () => void,
) {
  const controller = new AbortController();
  const options = { capture: true, signal: controller.signal };
  let leaf: Element | null = null;
  let current: Element | null = null;

  function inside(node: EventTarget | null): node is Element {
    return node instanceof Element && node !== root && root.contains(node);
  }

  function aim(node: EventTarget | null) {
    const next = inside(node) ? node : null;
    if (next === leaf) return;
    leaf = next;
    current = next && targetFor(root, next);
    highlight(current);
  }

  function take() {
    if (inside(current)) capture(anchorFor(root, current));
  }

  window.addEventListener("pointermove", event => aim(event.target), options);
  window.addEventListener("focusin", event => aim(event.target), options);

  // Native range inputs can change on touchstart and never dispatch a click.
  for (const type of ["touchstart", "touchend"]) {
    window.addEventListener(type, event => {
      if (!inside(event.target) || !event.target.matches('input[type="range"]')) return;
      event.stopImmediatePropagation();
      event.preventDefault();
      aim(event.target);
      if (type === "touchend") take();
    }, { ...options, passive: false });
  }

  // Intercept before React or native report handlers. Leave touch scrolling intact.
  for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click", "auxclick"]) {
    window.addEventListener(type, event => {
      if (!inside(event.target)) return;
      event.stopImmediatePropagation();
      event.preventDefault();
      aim(event.target);
      if (type === "click") take();
    }, options);
  }

  window.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopImmediatePropagation();
      cancel();
      return;
    }
    if (!current) return;
    if (!["ArrowUp", "ArrowDown", "Enter", " "].includes(event.key)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (event.key === "ArrowUp") {
      if (inside(current.parentElement)) current = current.parentElement;
    } else if (event.key === "ArrowDown") {
      let child = leaf;
      while (child && child !== current && child.parentElement !== current) child = child.parentElement;
      if (child) current = child;
    } else {
      take();
      return;
    }
    highlight(current);
  }, options);

  aim(document.activeElement);
  return () => controller.abort();
}
