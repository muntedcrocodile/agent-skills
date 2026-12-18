---
name: to-report
description: Create a standalone HTML report, explanation, comparison, or interactive visualization and publish it as a tailnet link the user can open or share. Use when the user asks for a report, an HTML doc, "to-report", or says "publish", or when HTML helps communicate the result.
license: AGPL-3.0-only
---

# To report

Build the report with the sibling [`html-artifact`](../html-artifact/SKILL.md)
skill and publish it with [`tailscale-share`](../tailscale-share/SKILL.md).
Read both before starting.

Write it as a document: concrete content, readable typography, responsive
layout and semantic controls. State real assumptions and decisions. Add
interaction when it helps explore the information. For exported scientific
figures, use a plotting tool and import the image so it inlines.

## Build, check, publish

1. Build `dist/index.html` with `html-artifact` in a task workspace outside the
   publishing folders.
2. Preview in a browser when available: narrow and wide layouts, the main
   interactions and console errors. Without a browser, inspect the markup and
   say what you could not check.
3. Publish the `dist/` folder with `tailscale-share`. For a public report, use
   `--public` and no `--name`, so the link is unlisted.
4. Return a short Markdown link using the URL the helper prints (the folder URL
   ending in `/`, never one ending in `index.html`), and say whether it is
   tailnet or public. Do not finish with only a local path when publishing was
   requested.
5. Send the verified link to the user on Matrix with
   [`matrix-notify`](../matrix-notify/SKILL.md).
