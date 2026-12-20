import { createContext, useContext, useEffect, useEffectEvent, useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { controlValue, resolve, selectedText, type Destination } from "./anchors";
import { copyText, download, loadNotes, saveNotes } from "./browser";
import { buildAgentText, empty, insert, parts, remove, type Artifact, type Anchor, type Notes, type Reference } from "./model";
import { Overlay } from "./Overlay";
import { startPicking } from "./picker";
import { QuoteButton } from "./QuoteButton";

const button = "rounded-md border border-stone-300 px-2.5 py-2 text-sm font-medium enabled:hover:bg-stone-100 disabled:opacity-50 dark:border-stone-600 dark:enabled:hover:bg-stone-800";
const link = "text-accent hover:underline dark:text-sky-300";
const drawer = matchMedia("(width < 64rem)");

type Summary = () => string;
const AgentContext = createContext<{
  summary: RefObject<Summary | null>;
  textForAgent: () => string;
} | null>(null);

function useCopy(textForAgent: () => string) {
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function copyForAgent() {
    const ok = await copyText(textForAgent());
    window.clearTimeout(timer.current);
    setCopied(ok);
    if (ok) timer.current = window.setTimeout(() => setCopied(false), 1800);
  }

  return { copyForAgent, copied };
}

// Call once in the component that owns settings, even when the refine panel is closed.
export function useAgentContext(getSettings: Summary) {
  const context = useContext(AgentContext);
  if (!context) throw new Error("useAgentContext requires ReaderNotes");
  const { summary, textForAgent } = context;
  useLayoutEffect(() => {
    summary.current = getSettings;
    return () => { summary.current = null; };
  }, [summary, getSettings]);
  return useCopy(textForAgent);
}

type ReaderNotesProps = { children: ReactNode } & Pick<Artifact, "sourcePath" | "version">;

export function ReaderNotes({ children, sourcePath, version }: ReaderNotesProps) {
  const summary = useRef<Summary | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const [key] = useState(() => `reader-notes:${JSON.stringify([location.pathname, document.title])}`);
  const [notes, setNotes] = useState(() => loadNotes(key));
  const caret = useRef({ start: notes.text.length, end: notes.text.length });
  const [saved, setSaved] = useState(true);
  const [preview, setPreview] = useState(false);
  const [picking, setPicking] = useState(false);
  const [narrow, setNarrow] = useState(drawer.matches);
  const [selection, setSelection] = useState<ReturnType<typeof selectedText>>(null);
  const [highlight, setHighlight] = useState<Destination>();
  const [status, setStatus] = useState("");
  const flash = useRef<number | undefined>(undefined);

  function update(next: Notes) {
    setNotes(next);
    setSaved(saveNotes(key, next));
    setStatus("");
  }

  function rememberCaret(input: HTMLTextAreaElement) {
    if (!selectedText(root.current!)) {
      caret.current = { start: input.selectionStart, end: input.selectionEnd };
    }
  }

  // Restore the insertion point as soon as the new token renders, before the next keystroke.
  const pendingCaret = useRef<number | null>(null);
  useLayoutEffect(() => {
    const position = pendingCaret.current;
    if (position === null) return;
    pendingCaret.current = null;
    caret.current = { start: position, end: position };
    editor.current?.focus({ preventScroll: true });
    editor.current?.setSelectionRange(position, position);
  }, [notes]);

  function stopPicking() {
    setPicking(false);
    setHighlight(undefined);
  }

  function toggleNotes() {
    stopPicking();
    if (notes.open && narrow && picking) return;
    update({ ...notes, open: !notes.open });
    if (!notes.open && !preview) pendingCaret.current = notes.text.length;
    else requestAnimationFrame(() => toggle.current?.focus());
  }

  function togglePicker() {
    window.clearTimeout(flash.current);
    setHighlight(undefined);
    setPicking(!picking);
    setStatus("");
  }

  function add(anchor: Anchor) {
    const result = insert(notes, anchor, caret.current.start, caret.current.end);
    window.getSelection()?.removeAllRanges();
    setSelection(null);
    stopPicking();
    setPreview(false);
    update(result.notes);
    pendingCaret.current = result.caret;
  }

  const onPick = useEffectEvent(add);
  const shortcut = useEffectEvent((event: KeyboardEvent) => {
    if (event.key === "Escape" && notes.open && narrow && !picking) {
      toggleNotes();
      return;
    }
    if (event.repeat || !event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (!["KeyN", "KeyP"].includes(event.code)) return;
    event.preventDefault();
    if (event.code === "KeyN") toggleNotes();
    else togglePicker();
  });

  useEffect(() => {
    const onResize = () => setNarrow(drawer.matches);
    const onSelection = () => setSelection(selectedText(root.current!));
    const onKey = (event: KeyboardEvent) => shortcut(event);
    drawer.addEventListener("change", onResize);
    document.addEventListener("selectionchange", onSelection);
    window.addEventListener("keydown", onKey);
    return () => {
      drawer.removeEventListener("change", onResize);
      document.removeEventListener("selectionchange", onSelection);
      window.removeEventListener("keydown", onKey);
      window.clearTimeout(flash.current);
    };
  }, []);

  useEffect(() => {
    if (!picking) return;
    return startPicking(root.current!, element => setHighlight(element ? { element } : undefined),
      anchor => onPick(anchor), stopPicking);
  }, [picking]);

  function jump(ref: Reference) {
    const destination = resolve(root.current!, ref);
    if (!destination) {
      setStatus(`[#${ref.id}] not found in current view`);
      return;
    }
    if (narrow) update({ ...notes, open: false });
    setStatus("");
    window.clearTimeout(flash.current);
    const { element, range } = destination;
    (range?.startContainer.parentElement ?? element).scrollIntoView({ block: "center", inline: "center" });
    setHighlight(destination);
    flash.current = window.setTimeout(() => setHighlight(undefined), 1600);
  }

  function referenceLink(ref: Reference) {
    return {
      title: `Jump to #${ref.id} · ${ref.label}`,
      onClick: () => jump(ref),
      onMouseEnter: () => {
        window.clearTimeout(flash.current);
        flash.current = undefined;
        setHighlight(resolve(root.current!, ref));
      },
      onMouseLeave: () => {
        if (flash.current === undefined) setHighlight(undefined);
      },
    };
  }

  function textForAgent() {
    const artifact = { title: document.title, url: location.href, sourcePath, version };
    return buildAgentText(artifact, notes, ref => {
      const target = resolve(root.current!, ref);
      return target && { value: controlValue(target.element) };
    }, summary.current?.());
  }

  const { copyForAgent, copied } = useCopy(textForAgent);
  const quote = () => selection && add(selection.anchor);
  const shown = notes.open && !(narrow && picking);
  return (
    <>
      <div className="font-sans text-sm text-stone-900 print:hidden dark:text-stone-100">
        {!shown && !picking && (
          <button type="button" ref={toggle} onClick={toggleNotes} aria-expanded={false}
            aria-controls="reader-notes" aria-keyshortcuts="Alt+N" title="Open notes (Alt+N)"
            className="fixed top-1/2 left-0 z-[52] -translate-y-1/2 rounded-r-lg bg-accent px-1.5 py-3 font-semibold tracking-wide text-white shadow-md [writing-mode:vertical-rl]">
            Notes
          </button>
        )}
        {shown && narrow && <button type="button" aria-label="Dismiss notes" onClick={toggleNotes}
          className="fixed inset-0 z-[51] bg-black/30" />}
        <aside id="reader-notes" aria-label="Reader notes" hidden={!shown}
          className="fixed inset-y-0 left-0 z-[52] w-[min(22rem,92vw)] overflow-y-auto overscroll-contain border-r border-stone-200 bg-white shadow-lg dark:border-stone-700 dark:bg-stone-900">
          <header className="sticky top-0 z-10 flex items-center justify-between bg-inherit px-4 py-3">
            <h2 className="text-lg font-semibold tracking-tight">Notes</h2>
            <button type="button" ref={shown ? toggle : undefined} onClick={toggleNotes} aria-expanded={shown}
              aria-controls="reader-notes" aria-keyshortcuts="Alt+N" title="Close notes (Alt+N)" className={link}>
              Close <span aria-hidden="true">←</span>
            </button>
          </header>
          <div className="space-y-4 px-4 pb-5">
            <p className={saved ? "text-xs text-stone-600 dark:text-stone-300" : "text-sm text-red-600 dark:text-red-300"} role="status">
              {saved ? "Notes stay in this browser only." : "Couldn’t save in this browser. Download your notes before leaving."}
            </p>
            <div>
              <div className="mb-2 flex items-center justify-between">
                <label htmlFor="reader-notes-text" className="font-medium">Your notes</label>
                <button type="button" className={link} aria-pressed={preview} onClick={() => setPreview(!preview)}>
                  {preview ? "Edit" : "Preview"}
                </button>
              </div>
              <textarea id="reader-notes-text" ref={editor} hidden={preview} value={notes.text}
                onSelect={event => rememberCaret(event.currentTarget)}
                onBlur={event => rememberCaret(event.currentTarget)}
                onChange={event => {
                  rememberCaret(event.currentTarget);
                  update({ ...notes, text: event.target.value });
                }}
                placeholder="Write a note, pick an element or quote selected text…"
                className="min-h-44 w-full resize-y rounded-lg border border-stone-300 bg-stone-50 p-3 text-base leading-relaxed dark:border-stone-600 dark:bg-stone-950" rows={8} />
              {preview && (
                <div className="min-h-44 rounded-lg bg-stone-100 p-3 text-base leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere] dark:bg-stone-800">
                  {notes.text ? parts(notes).map((part, i) => typeof part === "string" ? part :
                    <button type="button" key={i} {...referenceLink(part)} aria-label={`Jump to #${part.id} ${part.label}`}
                      className="rounded bg-sky-100 px-1.5 text-sm font-medium text-sky-900 hover:underline dark:bg-sky-900 dark:text-sky-100">
                      #{part.id}
                    </button>) : "No notes yet."}
                </div>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" title="Pick element (Alt+P)" aria-keyshortcuts="Alt+P"
                className={button} onClick={togglePicker}>
                {picking ? "Cancel pick" : "Pick element"}
              </button>
              <button type="button" className={button} disabled={!selection}
                onMouseDown={event => event.preventDefault()} onClick={quote}>Quote selection</button>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <button type="button" aria-live="polite" onClick={copyForAgent}
                className="min-w-28 rounded-md bg-sky-700 px-3 py-2 text-sm font-semibold text-white hover:bg-sky-800">
                {copied ? "Copied" : "Copy notes"}
              </button>
              <button type="button" className={link} onClick={() => download(textForAgent())}>Download .md</button>
              <button type="button" className="ml-auto text-red-700 hover:underline dark:text-red-300"
                onClick={() => {
                  if (confirm("Clear these notes and all references?")) {
                    update({ ...empty, open: true });
                    setHighlight(undefined);
                    setPreview(false);
                  }
                }}>Clear</button>
            </div>
            <p role="status" className="sticky top-12 bg-inherit text-sm font-medium empty:hidden">{status}</p>
            <section className="border-t border-stone-200 pt-4 dark:border-stone-700">
              <h3 className="font-semibold">References · {notes.refs.length}</h3>
              <ol className="divide-y divide-stone-200 dark:divide-stone-700">
                {notes.refs.map(ref => (
                  <li key={ref.id} className="flex items-start gap-3 py-3">
                    <button type="button" {...referenceLink(ref)} className="min-w-0 flex-1 text-left [overflow-wrap:anywhere]">
                      <span className={`font-medium ${link}`}>#{ref.id} · {ref.label}</span>
                      <span className="mt-1 line-clamp-3 text-xs text-stone-600 dark:text-stone-300">“{ref.quote}”</span>
                    </button>
                    <button type="button" aria-label={`Delete reference #${ref.id}`} className="text-xs hover:underline"
                      onClick={() => update(remove(notes, ref.id))}>Delete</button>
                  </li>
                ))}
              </ol>
            </section>
          </div>
        </aside>
        {picking && (
          <div role="status" className="fixed bottom-4 left-1/2 z-[70] flex w-max max-w-[94vw] -translate-x-1/2 items-center gap-4 rounded-lg bg-stone-900 px-4 py-3 text-white shadow-lg dark:bg-stone-100 dark:text-stone-900">
            <span>Pick an element · ↑ parent · ↓ child</span>
            <button type="button" onClick={stopPicking} className="shrink-0 underline">Cancel (Esc)</button>
          </div>
        )}
        {!picking && selection && <QuoteButton range={selection.range} onQuote={quote} />}
        {highlight && <Overlay destination={highlight} picking={picking} />}
      </div>
      <div ref={root} data-notes-root="" inert={narrow && shown} className={notes.open ? "lg:ml-[22rem] print:ml-0" : undefined}>
        <AgentContext value={{ summary, textForAgent }}>{children}</AgentContext>
      </div>
    </>
  );
}
