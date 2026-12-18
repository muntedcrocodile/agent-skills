from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("recipes", ROOT / "recipes/scripts/recipes.py")
recipes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recipes)


def recipe(slug: str, method: str, **extra) -> dict:
    return {"title": slug.title(), "slug": slug, "ingredients": [{"items": [
        {"id": "butter", "qty": "30 g", "name": "butter"}]}], "method": [{"text": method}], **extra}


class RecipeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.library = Path(self.temporary.name)
        (self.library / "recipes").mkdir()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def write(self, data: dict) -> None:
        (self.library / "recipes" / f"{data['slug']}.json").write_text(json.dumps(data))

    def test_build_renders_quantities_links_and_index(self) -> None:
        self.write(recipe("base", "Melt {butter}."))
        self.write(recipe("dish", "Melt {butter:half the butter (15 g)}, see [[base]]."))
        out = self.library / "site"
        self.assertEqual(recipes.build(self.library, out), [])
        page = (out / "dish/index.html").read_text()
        self.assertIn(">half the butter (15 g)</span>", page)
        self.assertIn('<a href="../base/">Base</a>', page)
        self.assertIn('href="dish/"', (out / "index.html").read_text())
        self.assertTrue((out / "template/index.html").exists())

    def test_source_links_are_escaped_and_require_https(self) -> None:
        source = {"heading": "Source", "url": "https://example.org/dish?a=1&b=2"}
        self.write(recipe("dish", "Add {butter}.", sections=[source]))
        out = self.library / "site"
        self.assertEqual(recipes.build(self.library, out), [])
        self.assertIn('href="https://example.org/dish?a=1&amp;b=2"', (out / "dish/index.html").read_text())
        for url in ("javascript:alert(1)", "https://", "https://name:pass@example.org", "https://["):
            source["url"] = url
            self.write(recipe("dish", "Add {butter}.", sections=[source]))
            with self.assertRaisesRegex(recipes.RecipeError, "HTTPS"):
                recipes.build(self.library, out)

    def test_unused_unknown_and_unquantified_ingredients_are_reported(self) -> None:
        self.write(recipe("dish", "Add {flour} and [[missing]]."))
        self.write(recipe("vague", "Add {butter:some butter}."))
        _, errors, warnings = recipes.load(self.library)
        text = "\n".join(errors)
        self.assertIn("unknown ingredient {flour}", text)
        self.assertIn("unknown recipe [[missing]]", text)
        self.assertIn("'butter' is never used", text)
        self.assertTrue(any("without a quantity" in w for w in warnings))
        with self.assertRaises(recipes.RecipeError):
            recipes.build(self.library, self.library / "site")


if __name__ == "__main__":
    unittest.main()
