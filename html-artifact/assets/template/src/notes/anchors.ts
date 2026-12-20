import type { Anchor } from "./model";

const headings = "h1,h2,h3,h4,h5,h6";
const controls = "input,select,textarea,[aria-valuenow]";
const meaningful = `${controls},[data-ref],[id],[aria-label],[role],li,tr,td,th,article,section,${headings},p,figure,summary,blockquote,pre`;

export function targetFor(root: Element, leaf: Element): Element {
  const match = leaf.closest(meaningful);
  return match && root.contains(match) && match !== root ? match : leaf;
}

function compact(text: string) {
  return text.trim().replace(/\s+/g, " ");
}

function snippet(element: Element) {
  if (element.matches("input,select,textarea")) return "";
  const text = element instanceof HTMLElement ? element.innerText : element.textContent;
  return compact(text ?? "").slice(0, 240);
}

export function controlValue(element: Element): string | undefined {
  if (element instanceof HTMLInputElement) {
    if (["password", "file", "hidden"].includes(element.type)) return;
    if (element.type === "checkbox" || element.type === "radio") return String(element.checked);
    return element.value;
  }
  if (element instanceof HTMLSelectElement) {
    return Array.from(element.selectedOptions, option => option.value).join(", ");
  }
  if (element instanceof HTMLTextAreaElement) return element.value;
  return element.getAttribute("aria-valuenow") ?? undefined;
}

function controlLabel(target: Element) {
  if (!(target instanceof HTMLInputElement || target instanceof HTMLSelectElement ||
        target instanceof HTMLTextAreaElement)) return;
  const label = target.labels?.[0]?.cloneNode(true) as Element | undefined;
  label?.querySelectorAll(controls).forEach(el => el.remove());
  return label?.textContent?.trim() || target.getAttribute("name") || target.getAttribute("data-ref") || target.id;
}

export function labelFor(target: Element) {
  return compact(target.getAttribute("aria-label") || controlLabel(target) ||
    target.querySelector(`${headings},:scope > strong:first-child`)?.textContent || snippet(target) || target.localName).slice(0, 80);
}

function selectorFor(root: Element, target: Element) {
  const path: string[] = [];
  for (let node: Element | null = target; node && node !== root; node = node.parentElement) {
    const ref = node.getAttribute("data-ref");
    if (ref || node.id) {
      const key = ref ? `[data-ref="${CSS.escape(ref)}"]` : `#${CSS.escape(node.id)}`;
      return [key, ...path].join(" > ");
    }
    let index = 1;
    for (let prev = node.previousElementSibling; prev; prev = prev.previousElementSibling) index++;
    path.unshift(`:nth-child(${index})`);
  }
  return [":scope", ...path].join(" > ");
}

export function anchorFor(root: Element, target: Element): Anchor {
  const label = labelFor(target);
  return {
    selector: selectorFor(root, target), label,
    quote: snippet(target) || label,
    pickedValue: controlValue(target),
  };
}

export function selectedText(root: Element) {
  const selection = window.getSelection();
  if (!selection?.rangeCount || selection.isCollapsed) return null;
  const range = selection.getRangeAt(0);
  const common = range.commonAncestorContainer;
  const quote = selection.toString();
  if (!root.contains(common) || !quote.trim()) return null;
  const leaf = common instanceof Element ? common : common.parentElement!;
  const target = targetFor(root, leaf);
  const before = document.createRange();
  before.selectNodeContents(target);
  before.setEnd(range.startContainer, range.startOffset);
  const raw = range.toString();
  const anchor = {
    ...anchorFor(root, target), quote, offset: before.toString().length,
    // Rendered selections may contain extra newlines across blocks.
    raw: raw !== quote ? raw : undefined,
  };
  return { anchor, range: range.cloneRange() };
}

export interface Destination {
  element: Element;
  range?: Range;
}

function visible(element: Element) {
  return element.checkVisibility({ visibilityProperty: true, opacityProperty: true });
}

function matchesSnippet(element: Element, anchor: Anchor) {
  return (snippet(element) || labelFor(element)) === anchor.quote;
}

// Locate a quote even when it crosses inline elements.
function rangeAt(element: Element, start: number, length: number): Range | undefined {
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  let end = start + length;
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const size = node.textContent?.length ?? 0;
    if (start >= 0 && start < size) range.setStart(node, start);
    if (end <= size) {
      range.setEnd(node, end);
      if (range.getClientRects().length) return range;
      break;
    }
    start -= size;
    end -= size;
  }
}

export function resolve(root: Element, anchor: Anchor): Destination | undefined {
  let target: Element | null;
  try {
    target = root.querySelector(anchor.selector);
  } catch {
    return;
  }
  const quote = anchor.raw ?? anchor.quote;
  if (target && visible(target)) {
    const text = target.textContent ?? "";
    if (anchor.offset === undefined) {
      // A stable key survives copy edits. Positional paths can point at a new row.
      if (!anchor.selector.includes(":nth-child(") || matchesSnippet(target, anchor) ||
          (anchor.pickedValue !== undefined && target.matches(controls) && labelFor(target) === anchor.label)) {
        return { element: target };
      }
    } else if (text.startsWith(quote, anchor.offset)) {
      const range = rangeAt(target, anchor.offset, quote.length);
      if (range) return { element: target, range };
    }
  }
  // A label elsewhere is not a substitute for a missing control.
  if (!quote || anchor.pickedValue !== undefined) return;
  if (anchor.offset === undefined) {
    // Avoid matching short labels inside unrelated words, e.g. "core" in "score".
    for (const element of root.querySelectorAll("*")) {
      if (matchesSnippet(element, anchor) && visible(element)) return { element };
    }
    return;
  }
  for (const scope of [target, root]) {
    if (!scope || !visible(scope)) continue;
    const text = scope.textContent ?? "";
    for (let i = text.indexOf(quote); i !== -1; i = text.indexOf(quote, i + quote.length)) {
      const range = rangeAt(scope, i, quote.length);
      const leaf = range?.startContainer.parentElement;
      if (range && leaf && visible(leaf)) {
        const element = targetFor(root, leaf);
        return { element, range };
      }
    }
  }
}
