import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
ORG = ROOT / "agent-organisation"
ASTRA = {"providerInstanceId": "codex", "model": "gpt-6.3-astra",
         "options": {"reasoningEffort": "medium", "serviceTier": "default"}}
SOL = {"providerInstanceId": "codex", "model": "gpt-6.2-sol",
       "options": {"reasoningEffort": "xhigh", "serviceTier": "default"}}
OPUS = {"providerInstanceId": "claudeAgent", "model": "claude-opus-5-5", "options": {"effort": "high"}}
# The owner's dated Opus override (OpenAI usage limit). Only this exact block is
# allowed, it must sit above the permanent rule, and it expires on its stated date.
OVERRIDE = " ".join("""
**Temporary override until 2026-12-22 16:11 AEDT (OpenAI usage reset; owner,
18 Dec):** route implementation, design and review roles straight to Claude
`claude-opus-5-5` without trying Codex first. Use target
`{"providerInstanceId":"claudeAgent","model":"claude-opus-5-5","options":{"effort":"high"}}`.
Implementers and design use effort high. Reviews use effort medium, or high
for large or risky diffs. Management is unchanged. After the reset the
Astra/Sol routing below applies again. Never use Luna.
""".split())


class AgentPolicyTests(unittest.TestCase):
    def test_copied_briefs_roles_and_skills_pin_the_route(self):
        files = [ORG / "SKILL.md", ORG / "assets/roster.md",
                 *sorted((ORG / "assets/briefs").glob("*.md")),
                 *sorted((ORG / "roles").glob("*.md")),
                 *sorted((ORG / "references").glob("*.md"))]
        files.extend(ROOT / name / "SKILL.md" for name in (
            "implementation", "handoff", "grilling", "openai-ui-design",
            "frontend-design", "web-design", "github-footer"))
        for path in files:
            with self.subTest(file=path.relative_to(ROOT)):
                text = path.read_text()
                normalized = " ".join(text.split())
                for setting in ("Claude `claude-opus-5-5`", "Codex `gpt-6.3-astra`",
                                "reasoningEffort=medium", "Codex `gpt-6.2-sol`",
                                "reasoningEffort=xhigh", "serviceTier=default", "Never use Luna.",
                                "verifies each finding", "Only approved fallback",
                                "OpenAI usage limit is hit", "stop and report", "Preserve permissions",
                                "every child, reviewer and handoff brief"):
                    self.assertIn(setting, normalized)
                self.assertIn("3D/CAD design and SVG/vector/mock design", normalized)
                lowered = text.lower()
                self.assertNotIn("gpt-6-luna", lowered)
                self.assertNotIn("no unasked fallback", lowered)
                # Luna appears only in the prohibition; Opus only as the management model.
                self.assertEqual(lowered.count("luna"), lowered.count("never use luna"))
                self.assertNotRegex(lowered.replace("claude-opus-5-5", ""),
                                    r"\b(glm|sonnet|opus|haiku|fable)\b|cheapest model")
                models = set(re.findall(r"gpt-\d[\w.]*-[a-z]+", lowered))
                self.assertLessEqual(models, {"gpt-6.3-astra", "gpt-6.2-sol"})
                # Each model is bound to its own effort: a swapped or stale effort fails.
                self.assertRegex(normalized, r"gpt-6\.3-astra`?,?(?: with)? `?reasoningEffort=medium")
                self.assertRegex(normalized, r"gpt-6\.2-sol`?,?(?: with)? `?reasoningEffort=xhigh")
                self.assertNotRegex(normalized, r"gpt-6\.3-astra`?,?(?: with)? `?reasoningEffort=(?!medium)")
                self.assertNotRegex(normalized, r"gpt-6\.2-sol`?,?(?: with)? `?reasoningEffort=(?!xhigh)")
                self.assertNotIn("reasoningeffort=high", lowered)
                self.assertNotIn("never fall back", lowered)
                # A temporary override is allowed only as the exact dated block,
                # once, above the permanent rule it suspends.
                marker = "**Temporary override"
                self.assertLessEqual(normalized.count(marker), 1)
                self.assertEqual(normalized.count(marker), normalized.count(OVERRIDE))
                if marker in normalized:
                    self.assertIn("2026-12-22", OVERRIDE)
                    self.assertLess(normalized.index(OVERRIDE), normalized.index("Model rule (owner)"))

    def test_organisation_files_carry_delegate_targets(self):
        files = [ORG / "SKILL.md", *sorted((ORG / "roles").glob("*.md")),
                 *sorted((ORG / "assets/briefs").glob("*.md")),
                 ROOT / "implementation/SKILL.md", ROOT / "handoff/SKILL.md"]
        for path in files:
            with self.subTest(file=path.relative_to(ROOT)):
                targets = [json.loads(match) for match in re.findall(r"`(\{\"providerInstanceId\".+?\})`", path.read_text())]
                self.assertIn(ASTRA, targets)
                self.assertIn(SOL, targets)
                self.assertIn(OPUS, targets)

    def test_reviewer_target(self):
        source = (ORG / "roles/pr-review-manager.md").read_text()
        target = json.loads(re.search(r"`target` set to `(.+?)`", source)[1])
        self.assertEqual(target, SOL)

    def test_jev_is_model_agnostic(self):
        # Jev is a generic skill for any model: it carries no agent routing.
        for path in (ROOT / "jev").rglob("*.md"):
            with self.subTest(file=path.relative_to(ROOT)):
                lowered = path.read_text().lower()
                self.assertNotRegex(lowered, r"claude|codex|gpt-|opus|luna|model rule|temporary override")

    def test_no_external_design_routing(self):
        # Jev is exempt: calling Jev through OpenRouter is the point of that skill.
        for path in (ROOT / "openai-ui-design/SKILL.md", ROOT / "web-design/SKILL.md",
                     ROOT / "openai-ui-design/agents/openai.yaml"):
            self.assertNotRegex(path.read_text().lower(), r"opencode run|openrouter|\bglm\b")
