---
name: html-artifact
description: Build a standalone HTML artifact (report, mock, visualisation or interactive explainer) as one self-contained index.html, written in React, strict TypeScript and Tailwind v4 and compiled with Bun. Use whenever you need to produce a standalone HTML page or file. The to-report and mock skills build with it.
license: AGPL-3.0-only
---

# HTML artifact

An artifact is **one `index.html` that holds everything**: markup, compiled
Tailwind CSS, bundled React and any images or fonts. It opens from `file://`
with no CDN, server or runtime fetch, so it can be published, emailed or
archived as is.

## Build

1. Copy `assets/template/` (next to this file) into a task workspace outside
   the publishing folders, for example `mkdir -p ~/work/<task>` and then
   `cp -R --no-preserve=mode <skill>/assets/template/. ~/work/<task>/`. The
   installed skill can be read-only; a plain copy keeps that, and then
   `bun install` and edits to `src/` fail. If you already copied it, run
   `chmod -R u+w ~/work/<task>`.
2. Install: `bun install --frozen-lockfile`. To add a dependency, use
   `bun add --exact <package>`, which updates `bun.lock`.
3. Write the content in `src/`. Set the title in `index.html` and the theme
   tokens in `src/app.css` (`@theme`).
4. `bun run check` (strict `tsc --noEmit`), then `bun run build`. The build
   writes `dist/index.html` and fails if the output is more than one file or
   still refers to anything outside itself.
5. When a browser is available, open `dist/index.html` at narrow (390) and wide
   (1440) widths, in light and dark, use the main controls, and check the
   console for errors. Without a browser, say what you could not check.
6. Publish the `dist/` folder, and only that folder, with
   [`tailscale-share`](../tailscale-share/SKILL.md). Never publish the
   workspace: it holds `node_modules` and sources.

## Reader notes

The template wraps `App` in `ReaderNotes` in `src/main.tsx`. Alt+N toggles
the sidebar and Alt+P picks a reference. Readers can also select text to
quote it. Notes stay in this browser, keyed by page path and title.

**Copy notes** gives an agent the title and URL, the note as written and a
list of its `[#n]` references with locators, quotes and live control values.
Pass `sourcePath` and `version` to `ReaderNotes` when known. Give items readers
might cite a stable, unique `data-ref`, especially in charts and sortable lists.
Existing IDs work too. Use a record key that survives reordering.

Keep `ReaderNotes` on mocks. In the component that owns the settings, even
when the refine panel is closed, register the settings text without a header.
Both copy buttons then put it before the notes and references.

```tsx
import { useAgentContext } from "./notes/ReaderNotes";

// In App
const { copyForAgent, copied } = useAgentContext(() => settingsSummary(settings, limits));
// In the refine panel
<button onClick={copyForAgent}>{copied ? "Copied" : "Copy settings for an agent"}</button>
```

## Rules

- **Real content.** No template text, placeholder names or example data left
  over. State real assumptions and decisions.
- **Strict types.** No `any`, no `@ts-ignore`. Type data shapes explicitly.
- **Everything inlines.** Import images from `src/` in TypeScript, and put fonts
  in CSS with `@font-face { src: url("./font.woff2") }`; both end up inside the
  file. Never link a CDN, web font or remote image.
- **Logic apart from UI.** When the artifact has logic (calculations, state
  transitions, data shaping), put it in plain TypeScript modules with no React
  or DOM imports, and keep components a thin shell that calls them.
- **No secrets.** No API keys, tokens, private hostnames or personal data the
  audience should not see.
- **Accessible and responsive.** Semantic elements, named controls, keyboard
  reachable, readable from phone to desktop, both colour schemes.

The template pins Bun-compatible versions of React, Tailwind v4,
`bun-plugin-tailwind` and TypeScript. `bunfig.toml` stops Bun installing the
plugin's `bun` peer, since the Bun on `PATH` already provides it.
