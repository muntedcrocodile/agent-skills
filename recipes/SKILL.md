---
name: recipes
description: Write, convert, edit and publish recipes in the user's standard format (ingredients with quantities at the top; a numbered method that states the quantity every time it uses an ingredient) as pages in a navigable HTML recipe site with an index. Use when the user shares or asks for a recipe, wants one reformatted, scaled, corrected or added to their recipe collection, or asks for the recipe site or template.
license: AGPL-3.0-only
---

# Recipes

Recipes live as JSON in a library folder and are rendered into one static site:
an index page, one page per recipe, and a `template/` page that shows the standard.
Use `scripts/recipes.py` (Python 3, standard library); resolve its path relative to
this SKILL.md, including through symlinks.

Library location: `--library`, else `$RECIPES_LIBRARY`, else `recipes.library` in
`~/.config/agent-skills/config.json` (or `$AGENT_SKILLS_CONFIG`), else
`~/Documents/recipes`. Run `recipes.py path` to see it. Recipes are in
`<library>/recipes/<slug>.json` and the generated site is in `<library>/site/`.

## The standard

1. **Ingredients first.** List every ingredient with a quantity and unit, using metric units first
   (`225 g`, `375 ml`, `1 tsp`). Only seasoning may be "to taste". Group them
   (e.g. Cheese, Sauce, To finish) when there are more than about 8.
2. **Method is numbered.** One action per step, in the order you cook. A step may have a short title.
3. **Quantities in the method.** Whenever a step uses an ingredient, it states
   the amount used *in that step*. If a step uses part of an ingredient, it says
   how much ("half the seasoning, about 2 tsp").
4. **Cues.** Each step gives the heat level, the time and the sign that it's done
   ("until it coats the back of a spoon").
5. **Notes come last.** Tips, troubleshooting, substitutions, storage and the
   science go in sections after the method, never inside a step.
6. **Sub-recipes get their own page.** A component that is made separately
   (a stock, a sauce base, an emulsifier) becomes its own recipe, and the parent
   recipe lists it as an ingredient linked with `"recipe": "<slug>"`.

Write in plain, direct English. Turn jokey or rambling source material into
clear instructions, but keep every quantity and every technique that matters. Check any
arithmetic or chemistry (totals, splits, scaled amounts, reaction masses) before
writing it down, and show the working in a note when it isn't obvious.

## Recipe JSON

```json
{
  "title": "Dish name", "slug": "dish-name",
  "summary": "One or two sentences.",
  "serves": "4", "makes": "", "time": "30 minutes", "tags": ["pasta"],
  "ingredients": [
    {"group": "Sauce", "items": [
      {"id": "butter", "qty": "30 g", "name": "butter"},
      {"id": "cheese", "qty": "200 g", "name": "cheddar", "prep": "grated",
       "note": "Optional sub-line.", "optional": false, "recipe": "other-slug"},
      {"id": "salt", "qty": "", "name": "Salt", "prep": "to taste"}
    ]}
  ],
  "method": [
    {"title": "Make the roux", "text": "Melt {butter} over medium-low heat..."},
    {"text": "Stir in {cheese:half the cheddar (100 g)}, then see [[other-slug]]."}
  ],
  "sections": [
    {"heading": "Troubleshooting", "text": "Optional intro.", "items": ["..."]},
    {"heading": "Source", "text": "Adapted from the original recipe.", "url": "https://example.org/recipe/"}
  ]
}
```

Method syntax: `{id}` renders as **qty + name** (for example **30 g butter**).
`{id:custom text}` is for partial or reworded amounts and must contain a quantity.
`[[slug]]` links to another recipe, and `**bold**` emphasises text. The script rejects
an ingredient that the method never references, an unknown id or link, or a missing quantity. It warns
when a custom mention has no quantity in it. Section items use the same syntax.

## Workflow

1. Run `recipes.py new <slug> --title "..."` to create a skeleton, or edit an existing
   `<library>/recipes/<slug>.json`. Keep the slug short and stable, because it is the page URL.
2. Read the `recipes` settings from the local config above. For the configured
   library, use `bash "<public_site.build_script>"` when set to preserve its theme.
   Otherwise run `recipes.py build`. Fix every error and warning, then build again.
3. Check a page in a browser if one is available. On narrow screens the ingredients sit above the method;
   on wide screens they sit in a column beside it.
4. For additions and edits to the configured library, publish to
   `recipes.public_site.url` by default with `bash "<public_site.publish_script>"`.
   This is the owner's standing public destination for that collection. Publish
   only the generated static site. Skip publishing for drafts, private requests,
   and alternate libraries. If the public settings are missing or deployment
   fails, report the problem without switching to a tailnet share.
5. Check the live index and each changed recipe over HTTPS. Return the public
   index and direct recipe links (`<index>/<slug>/`). For adapted recipes, credit
   the author and include the original HTTPS link in a Source section.

Keep the public URL and absolute Bash script paths in the local config under
`recipes.public_site` (`url`, `build_script`, `publish_script`). The publisher
updates the same site in place. Keep server details and credentials out of this skill.

Don't edit `site/` by hand, because the next build replaces it. To change the look,
edit `assets/` (`recipe.html`, `index.html`, `style.css`, `recipe.js`). To change the
template page, edit `assets/template.json`.

The pages work without JavaScript. With it, readers can tick off ingredients and
steps (saved in the browser), clear the ticks, keep the screen awake while cooking,
and search the index by name or ingredient.
