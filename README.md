# Agent skills

Reusable, optional skills for coding and research agents. Original skills are
licensed under **AGPL-3.0-only**; see [LICENSE](LICENSE). Imported Matt Pocock
skills retain their MIT license; see [THIRD_PARTY.md](THIRD_PARTY.md) for sources
and pinned revisions.

| Skill | Purpose |
| --- | --- |
| [web-design](web-design/SKILL.md) | Recommend and discuss a Bun/Tailwind v4 React stack, then build; optional self-hosted Convex bundle. |
| [frontend-design](frontend-design/SKILL.md) | Design and implement a deliberate visual interface. |
| [openai-ui-design](openai-ui-design/SKILL.md) | Keep UI design in Codex and verify the interface. |
| [jev](jev/SKILL.md) | Delegate typed semantic decisions and batches to Jev, with a portable Python client. |
| [t3-thread-search](t3-thread-search/SKILL.md) | Search T3 Code threads read-only, then rank candidates with live Jev and report the cost. |
| [reference-projects](reference-projects/SKILL.md) | Locate, clone, and safely refresh reference checkouts for code inspection. |
| [tailscale-share](tailscale-share/SKILL.md) | Publish static artifacts privately through Serve or publicly through Funnel. |
| [html-artifact](html-artifact/SKILL.md) | Build one self-contained `index.html` from React, strict TypeScript and Tailwind v4 with Bun. |
| [to-report](to-report/SKILL.md) | Build an HTML report with html-artifact and publish a clickable tailnet link. |
| [mock](mock/SKILL.md) | Build a playable html-artifact mock with a refine panel, publish it and refine it with the owner. |
| [recipes](recipes/SKILL.md) | Write recipes to a standard (quantities in every method step) and publish them as an indexed HTML site. |
| [journal](journal/SKILL.md) | Track items (bugs, follow-ups, ideas, decisions) per project with statuses and attribution, in one central SQLite-backed service with a live tailnet page per project. |
| [matrix-notify](matrix-notify/SKILL.md) | Send personal Matrix notifications and tailnet links, including in encrypted rooms. |
| [grill-with-docs](grill-with-docs/SKILL.md) | Interview the user to align on a plan, recording shared terminology and significant decisions. |
| [to-spec](to-spec/SKILL.md) | Turn an aligned conversation into a spec and publish it to the project issue tracker. |
| [implementation](implementation/SKILL.md) | Manage subagents implementing a spec, integrate their work, and verify complete coverage. |
| [agent-organisation](agent-organisation/SKILL.md) | Run a hierarchy of T3 agent threads: MMA, project managers, milestone leads, a PR review manager and subagents. |
| [github-footer](github-footer/SKILL.md) | Sign each GitHub post with the agent's thread, model creator, model and thinking level. |
| [wait-what](wait-what/SKILL.md) | Re-explain a technical issue in simplified English using the project's glossary. |
| [grilling](grilling/SKILL.md) | Supporting interview discipline used by grill-with-docs. |
| [domain-modeling](domain-modeling/SKILL.md) | Supporting terminology, glossary, and decision-record discipline used by grill-with-docs. |

## Model routing

**Temporary override until 2026-12-22 16:11 AEDT (OpenAI usage reset; owner,
18 Dec):** route implementation, design and review roles straight to Claude
`claude-opus-5-5` without trying Codex first. Use target
`{"providerInstanceId":"claudeAgent","model":"claude-opus-5-5","options":{"effort":"high"}}`.
Implementers and design use effort high. Reviews use effort medium, or high
for large or risky diffs. Management is unchanged. After the reset the
Astra/Sol routing below applies again. Never use Luna.

Model rule (owner). Management (MMA, project managers, milestone leads, PR
review managers): Claude `claude-opus-5-5`, effort high. Implementation,
fixes, 3D/CAD design and SVG/vector/mock design: Codex `gpt-6.3-astra`,
`reasoningEffort=medium`, `serviceTier=default`; `delegate_task` target
`{"providerInstanceId":"codex","model":"gpt-6.3-astra","options":{"reasoningEffort":"medium","serviceTier":"default"}}`.
Every review or audit: Codex `gpt-6.2-sol`, `reasoningEffort=xhigh`,
`serviceTier=default`; target
`{"providerInstanceId":"codex","model":"gpt-6.2-sol","options":{"reasoningEffort":"xhigh","serviceTier":"default"}}`.
The lead verifies each finding before acting on it. Never use Luna.
Only approved fallback: when a Codex delegation fails because the OpenAI
usage limit is hit, run that role on Claude `claude-opus-5-5`, target
`{"providerInstanceId":"claudeAgent","model":"claude-opus-5-5","options":{"effort":"high"}}`
(implementers effort high; reviews medium, or high for large or risky diffs).
Tell your superior and switch back when the limit resets. For any other
unavailability, stop and report. Preserve permissions. Only an explicit owner
override changes the route for its stated scope. Include these rules in every
child, reviewer and handoff brief.

## Optional, on-demand instructions

Installing a skill makes it available; it does not make its workflow mandatory.
Agents may choose a relevant skill, or a user may explicitly request one. Skill
hosts can show names and descriptions for discovery, then read the full
`SKILL.md` only when selected. Supporting resources are read only as needed.
No skill bodies are copied into an always-loaded `AGENTS.md` or system prompt.

This is normal automatic discovery with on-demand loading, rather than
explicit-invocation-only mode. A host may also offer individual enable/disable
controls. See [Codex skill discovery](https://developers.openai.com/codex/skills/)
and [OpenCode skills](https://opencode.ai/docs/skills/).

## Install

Clone this public repository to a location you control:

```bash
git clone https://github.com/muntedcrocodile/agent-skills.git
```

On a fresh setup, link the checkout into the discovery location your agent
supports. For example, current Codex uses `~/.agents/skills`; OpenCode uses
`~/.config/opencode/skills`. Preserve any existing skills and system bundles
when merging or repointing an existing directory. Individual skill folders can
also be linked instead of the entire checkout.

To include the library in another Git repository:

```bash
git submodule add https://github.com/muntedcrocodile/agent-skills.git skills
git submodule update --init --recursive
```

Each parent records a skills commit. Edit and commit inside the skills checkout,
push the skills repository, then update each parent's submodule pointer. A
parent stores the revision, not a second copy of the skill files in its history.

## Configuration and dependencies

Skills discover local context or use configurable paths; no particular personal
workspace, machine, or tailnet is assumed. Keep local configuration, credentials,
and generated output outside tracked source files.

Optional personal preferences can be kept in
`~/.config/agent-skills/config.json`, or another path selected with
`AGENT_SKILLS_CONFIG`. For example:

```json
{
  "reference-projects": {
    "checkouts": "~/.local/share/reference-projects/checkouts"
  },
  "tailscale-share": {"root": "~/Public/agent-share"}
}
```

Environment overrides take precedence. Do not commit a personal configuration
to this public repository.

The sharing helper needs Python 3.10+ and the Tailscale CLI. It discovers the
current connected device's DNS name. Optional environment variables:

- `TAILSCALE_SHARE_TAILNET`: require a particular tailnet name before sharing.
- `TAILSCALE_SHARE_ROOT`: choose the local artifact folder; the default is
  `~/Public/agent-share`, with separate `tailnet/` and `public/` directories.
- `REFERENCE_PROJECTS_ROOT`: reference checkout location used by the research skill.

Tailscale account enrollment, access policy, and HTTPS availability belong to
the user's environment. Sharing is private by default. Public publishing needs
a user request and uses a separate Funnel endpoint. Running the helper modifies
that local sharing configuration; merely installing or reading the skill does
not publish anything.

HTML artifacts (reports and mocks) need Bun: `bun run build` compiles React,
TypeScript and Tailwind v4 at build time into one self-contained `index.html`
with no CDN or runtime fetches. Git is needed for reference-repository
workflows.

Matrix notifications use the pinned `matrix-nio[e2e]` dependency. Run
`matrix-notify/scripts/setup.sh`, copy its `.env.example` to a private env file,
and run `matrix-notify/scripts/notify.sh init` once to create a dedicated device.
The default env path is `~/.config/agent-skills/matrix.env`; keep the actual
credentials and persistent device store outside this public checkout. See the
skill for overrides and the HTML-to-tailnet workflow for long reports.

## Develop and verify

```bash
python3 -m unittest discover -s tests -v
bun test web-design/tests
```

Tests use temporary directories and a fake Tailscale CLI; they do not configure
a real network endpoint. Before publishing a change, review every tracked file
for credentials, personal hostnames, addresses, tailnet names, private paths, and
generated artifacts. Use neutral fixtures and placeholders in examples. Third-
party system/plugin skills are not distributed or relicensed by this project.
