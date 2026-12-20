---
name: mock
description: Build an interactive, playable HTML mock of a UI, interaction or piece of logic so the owner can try it, tune it and approve it before anyone writes product code. Use when the user asks for a mock, a clickable design, "something to play with", or wants to compare or refine how a feature should look or behave.
license: AGPL-3.0-only
---

# Mock

A mock is **a playable artifact that answers one design question**. Once the
owner approves it, a spec points to it. It never ships. Every mock is a
standalone [`html-artifact`](../html-artifact/SKILL.md) build, never a route or
branch in the product app.

## 1. State the question

Put it in one line at the top of `decisions.md`, with the owner's request quoted
verbatim underneath. It picks the shape:

- **"How should this behave or feel?"** → **tunable**: one design plus the
  refine panel (§4).
- **"Which of these approaches?"** → **variants** (§5).
- **"Does this logic or state model hold up?"** → **logic demo** (§3).

If it is unclear and the owner is around, ask.

## 2. Build

- **Logic apart from UI.** The logic that answers the question lives in
  `src/logic.ts`: a pure reducer, a state machine with explicit legal
  transitions, or pure functions over a plain type, whichever fits. No React or
  DOM imports. Components render its state and dispatch into it. This module is
  what gets lifted into the product later.
- **In context.** Mount the mock in a realistic mocked host (the panel or page
  it will live in) with real-looking content and density.
- **The project's look.** Its tokens and locally bundled fonts, both themes if
  it has them.
- **Really interactive.** Hover, click, drag, keys and touch do what the product
  would. State lives in memory; reload resets.

## 3. Logic demo layout

Domain language throughout, written for a non-developer. Top to bottom: title
and the question; **current state** as labelled fields (not JSON), re-rendered
after every action with the change called out; **free-play** buttons, one per
action; **scenario tabs**, each a short description then its steps as real
buttons, resetting to a known state when opened. Cover the happy path, an edge
case and an attempt at something illegal.

## 4. Refine panel (every tunable mock)

A side panel, "Try and refine", with one control per open parameter:

- **Sliders** show the value and unit. You set default limits; small editable
  min and max boxes either side apply on Enter or blur, undo an impossible
  range (min ≥ max), clamp the value, and get an accent outline when changed.
- **Selects and checkboxes** for discrete choices and the variant.
- **Reset** restores defaults and default limits.
- **"Copy settings for an agent"** and **"Copy notes"** copy the same text.
  Use `useAgentContext` and its `copyForAgent` helper (see
  [Reader notes](../html-artifact/SKILL.md#reader-notes)). `ReaderNotes` adds
  the mock's name, version, URL and source path, then appends the owner's
  notes and references after the settings. Include every value with its unit,
  slider limits with owner changes and starting limits, defaults, theme,
  variant and "Changed from the defaults: …". Show only "Copied" on success.
  The helper falls back to a prompt.

Give each refine control and key mock element a unique, stable `data-ref`.
Add a short "how it works" list and a hint line explaining whatever is under
the pointer.

## 5. Variants

Structurally different (layout, hierarchy, main affordance), not recoloured.
Default 3, cap 5; if two come out alike, redo one with "don't use X". Switch
with `?variant=A`, the ← and → keys (ignored while typing in a field) and the
panel's select. Label each like "B (Sidebar layout)". Expect the answer to mix
them; that mix is the design.

## 6. Layout and test

`<name>-mock-v<N>/` is an html-artifact workspace plus `decisions.md` and a
Playwright test. **Publish as soon as the build passes**: the owner seeing the
mock early matters more than polish. Write and run the test after publishing.
It opens `dist/index.html` at 1440 and 390 wide, drives every control as the
owner would (refine limits and copy included), asserts behaviour rather than
pixels and fails on any page error. Pick a refine control in a note, edit the
control and check that both buttons copy identical settings, notes and
references with the new value. Name steps in plain words; they become the
spec's acceptance checklist.

## 7. Publish and refine

1. Publish `dist/` with [`tailscale-share`](../tailscale-share/SKILL.md) as
   `<project>-<name>-mock-v<N>`.
2. Give the URL in plain text, then ask **one** question with the question
   tool, URL included: "paste your copied settings", "approve" or "change
   something".
3. Each round: quote the owner verbatim in `decisions.md`, make their picks the
   defaults, widen any limit a pick sits on, rebuild and republish with
   `--replace`, then rerun the test. A structural redesign is a new `-v<N+1>`;
   keep the old one live.
4. On approval, record it and the final defaults in `decisions.md`.

## 8. Capture

Push the approved mock to the project repo's `mocks` branch, an orphan branch
that holds only mocks and takes direct pushes with no PR. Create it with
`git switch --orphan mocks` if it does not exist, and check that no branch rule
covers it. Commit `<name>-v<N>/` with `index.html` (from `dist/`),
`src/logic.ts`, `decisions.md` and the test, then push.

when running [`to-spec`](../to-spec/SKILL.md) relevent to this mock link the mock by its commit SHA
(`https://github.com/<owner>/<repo>/blob/<sha>/<name>-v<N>/index.html`) so the
link never changes. Link the tailnet URL too while it is live. The refine panel is not a product feature
unless the owner asks for one.

## Anti-patterns

- A picture, when the question is about behaviour.
- A widget alone on a blank page.
- Logic inside components, or `logic.ts` importing React or the DOM.
- Variants that differ only in colour or copy.
- Hard-coded colours or fonts instead of the project's tokens.
- Holding the URL back for polish or tests.
- Copying mock components into the product. Lift `logic.ts`; rebuild the UI from
  the spec.
