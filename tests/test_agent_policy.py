from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
ORG = ROOT / "agent-organisation"


class AgentPolicyTests(unittest.TestCase):
    def test_copied_briefs_roles_and_skills_pin_the_route(self):
        files = [ORG / "SKILL.md", ORG / "assets/review-queue.md",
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
                                "normal/default", "No unasked fallback"):
                    self.assertIn(setting, text)
                self.assertNotRegex(text.lower(), r"\b(glm|sonnet|opus|haiku|fable)\b|cheapest model")

    def test_briefs_and_queue_carry_boundaries_and_escalation(self):
        for path in [ORG / "assets/review-queue.md", *sorted((ORG / "assets/briefs").glob("*.md"))]:
            with self.subTest(file=path.name):
                text = " ".join(path.read_text().lower().split())
                for term in ("2026-12-14", "100 * current > 130 * baseline", "round 10",
                             "no round 11", "parallel reviewers", "zero to positive", "freeze",
                             "push", "retarget", "handoff", "owner", "split/stop/continue",
                             "ci", "correctness", "optional"):
                    self.assertIn(term, text)

    def test_no_external_design_or_judgment_routing(self):
        self.assertIn("allow_implicit_invocation: false", (ROOT / "jev/agents/openai.yaml").read_text())
        self.assertIn("--validate-only", (ROOT / "jev/SKILL.md").read_text())
        for path in (ROOT / "openai-ui-design/SKILL.md", ROOT / "web-design/SKILL.md",
                     ROOT / "openai-ui-design/agents/openai.yaml", ROOT / "jev/SKILL.md"):
            self.assertNotRegex(path.read_text().lower(), r"opencode run|openrouter|\bglm\b")
