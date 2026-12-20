import { empty, type Notes, type Reference } from "./model";

function validReference(ref: Reference) {
  return ref && Number.isSafeInteger(ref.id) && ref.id > 0 &&
    typeof ref.selector === "string" && typeof ref.label === "string" &&
    (ref.pickedValue === undefined || typeof ref.pickedValue === "string") &&
    typeof ref.quote === "string" && (ref.raw === undefined || typeof ref.raw === "string") &&
    (ref.offset === undefined || Number.isSafeInteger(ref.offset));
}

export function loadNotes(key: string): Notes {
  try {
    const value: Notes = JSON.parse(localStorage.getItem(key) ?? "null");
    if (value && typeof value.open === "boolean" && typeof value.text === "string" &&
        Number.isSafeInteger(value.next) && value.next >= 1 && Array.isArray(value.refs) &&
        value.refs.every(ref => validReference(ref) && ref.id < value.next)) return value;
  } catch { /* Storage may be blocked, or a saved record damaged. */ }
  return empty;
}

export function saveNotes(key: string, notes: Notes): boolean {
  try {
    localStorage.setItem(key, JSON.stringify(notes));
    return true;
  } catch {
    return false;
  }
}

export function download(text: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/markdown;charset=utf-8" }));
  link.download = "notes.md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    window.prompt("Copy this text for an agent:", text);
    return false;
  }
}
