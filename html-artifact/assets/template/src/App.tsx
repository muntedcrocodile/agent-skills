import { useState } from "react";

// Placeholder: replace the title, copy and control with the artifact's real content.
export function App() {
  const [expanded, setExpanded] = useState(false);

  return (
    <main className="min-h-screen bg-stone-50 font-sans text-stone-900 dark:bg-stone-950 dark:text-stone-100">
      <div className="mx-auto max-w-3xl px-6 py-12 sm:py-20">
        <p className="text-sm font-semibold uppercase tracking-widest text-accent dark:text-sky-400">Artifact</p>
        <h1 className="mt-3 text-4xl font-semibold tracking-tight sm:text-5xl">Artifact title</h1>
        <p className="mt-6 text-lg text-stone-600 dark:text-stone-400">
          Replace this placeholder with the outcome, assumptions and decisions.
        </p>
        <button
          type="button"
          aria-expanded={expanded}
          aria-controls="details"
          onClick={() => setExpanded((open) => !open)}
          className="mt-8 rounded-md bg-accent px-4 py-2 font-medium text-white hover:bg-sky-800"
        >
          {expanded ? "Hide details" : "Show details"}
        </button>
        <section
          id="details"
          hidden={!expanded}
          className="mt-6 border-t border-stone-300 pt-6 dark:border-stone-700"
        >
          <p>Details go here.</p>
        </section>
      </div>
    </main>
  );
}
