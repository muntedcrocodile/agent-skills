from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
ORG = ROOT / "agent-organisation"


class AgentPolicyTests(unittest.TestCase):
    def test_copied_briefs_roles_and_skills_pin_the_route(self):
        files = [ORG / "SKILL.md", ORG / "assets/roster.md",
                 *sorted((ORG / "assets/briefs").glob("*.md")),
                 *sorted((ORG / "roles").glob("*.md")),
                 *sorted((ORG / "references").glob("*.md"))]
        files.extend(ROOT / name / "SKILL.md" for name in (
            "implementation", "handoff", "grilling", "openai-ui-design",
            "frontend-design", "web-design", "jev", "github-footer"))
        for path in files:
            with self.subTest(file=path.relative_to(ROOT)):
                text = path.read_text()
                for setting in ("Codex", "gpt-6.3-astra", "reasoningEffort=high",
                                "gpt-6-luna", "serviceTier=default", "No unasked fallback"):
                    self.assertIn(setting, text)
                normalized = " ".join(text.split())
                self.assertIn("initial, parallel and follow-up reviews", normalized)
                self.assertIn("orchestration, implementation and fixes", normalized)
                self.assertNotRegex(text.lower(), r"\b(glm|sonnet|opus|haiku|fable)\b|cheapest model")

    def test_reviewer_target(self):
        import json
        import re
        source = (ORG / "roles/pr-review-manager.md").read_text()
        target = json.loads(re.search(r"`target` set to `(.+?)`", source)[1])
        self.assertEqual(target, {"providerInstanceId": "codex", "model": "gpt-6-luna",
                                  "options": {"reasoningEffort": "high", "serviceTier": "default"}})

    def test_no_external_design_or_judgment_routing(self):
        self.assertIn("allow_implicit_invocation: false", (ROOT / "jev/agents/openai.yaml").read_text())
        self.assertIn("--validate-only", (ROOT / "jev/SKILL.md").read_text())
        for path in (ROOT / "openai-ui-design/SKILL.md", ROOT / "web-design/SKILL.md",
                     ROOT / "openai-ui-design/agents/openai.yaml", ROOT / "jev/SKILL.md"):
            self.assertNotRegex(path.read_text().lower(), r"opencode run|openrouter|\bglm\b")
