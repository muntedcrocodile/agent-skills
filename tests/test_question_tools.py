from __future__ import annotations

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("`AskUserQuestion`", "`request_user_input`", "`question`")


class QuestionToolTests(unittest.TestCase):
    """Skills that ask the user questions must default to the harness question tool."""

    def test_skills_that_ask_name_each_harness_tool(self) -> None:
        for skill in ("grilling", "domain-modeling", "web-design"):
            text = (ROOT / skill / "SKILL.md").read_text()
            for tool in TOOLS:
                self.assertIn(tool, text, f"{skill} does not name {tool}")
            self.assertIn("(Recommended)", text, skill)

    def test_grilling_puts_the_tool_first_and_text_template_under_fallback(self) -> None:
        text = (ROOT / "grilling/SKILL.md").read_text()
        tool_section = text.index("## Ask with the question tool")
        fallback = text.index("## Fallback: plain text")
        self.assertLess(tool_section, fallback)
        self.assertGreater(text.index("❓"), fallback)
        self.assertGreater(text.index("➡️"), fallback)
        self.assertGreater(text.index('"yes" accepts'), fallback)
        self.assertIn("Up to 4 questions per call", text)
        self.assertNotIn("plane text", text)

    def test_grill_with_docs_loads_its_skills_without_a_skill_tool(self) -> None:
        text = (ROOT / "grill-with-docs/SKILL.md").read_text()
        self.assertIn("../grilling/SKILL.md", text)
        self.assertIn("../domain-modeling/SKILL.md", text)
        self.assertIn("question tool", text)


if __name__ == "__main__":
    unittest.main()
