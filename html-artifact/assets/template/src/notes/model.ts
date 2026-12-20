export interface Anchor {
  selector: string;
  label: string;
  quote: string;
  pickedValue?: string;
  // UTF-16 offset within the target, to distinguish repeated selections.
  offset?: number;
  raw?: string;
}

export type Reference = Anchor & { id: number };

export interface Notes {
  open: boolean;
  text: string;
  refs: Reference[];
  next: number;
}

export const empty: Notes = { open: false, text: "", refs: [], next: 1 };

export function insert(notes: Notes, anchor: Anchor, start: number, end: number) {
  const id = notes.next;
  const prefix = notes.text.slice(0, start) + `[#${id}]`;
  return {
    caret: prefix.length,
    notes: {
      open: true, text: prefix + notes.text.slice(end),
      refs: [...notes.refs, { ...anchor, id }], next: id + 1,
    },
  };
}

export function remove(notes: Notes, id: number): Notes {
  return {
    ...notes,
    text: notes.text.replaceAll(`[#${id}]`, ""),
    refs: notes.refs.filter(ref => ref.id !== id),
  };
}

export function parts(notes: Notes) {
  const byToken = new Map(notes.refs.map(ref => [`[#${ref.id}]`, ref]));
  return notes.text.split(/(\[#\d+\])/g).map(piece => byToken.get(piece) ?? piece);
}

export interface Artifact {
  title: string;
  url: string;
  version?: string;
  sourcePath?: string;
}

export function buildAgentText(
  artifact: Artifact,
  notes: Notes,
  lookup: (ref: Reference) => { value?: string } | undefined,
  settings = "",
): string {
  const { title, version, url, sourcePath } = artifact;
  const header = [title, version, `URL: ${url}`, sourcePath && `Source: ${sourcePath}`];
  const sections = [header.filter(Boolean).join(" · ")];
  if (settings.trim()) sections.push(settings);
  if (notes.text.trim()) sections.push(`Notes:\n${notes.text}`);
  if (notes.refs.length) {
    const lines = notes.refs.map(ref => {
      const live = lookup(ref);
      const fields = [`[#${ref.id}] ${ref.label}`, ref.selector, `“${ref.quote}”`];
      if (live?.value !== undefined) fields.push(`value: ${live.value || '""'}`);
      else if (ref.pickedValue !== undefined) fields.push(`value at pick: ${ref.pickedValue || '""'}`);
      if (!live) fields.push("not found in current view");
      return fields.join(" · ");
    });
    sections.push(`References:\n${lines.join("\n")}`);
  }
  return sections.join("\n\n");
}
