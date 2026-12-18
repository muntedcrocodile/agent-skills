#!/usr/bin/env python3
"""Validate and render a recipe library into a static, navigable HTML site.

Recipes are JSON files in <library>/recipes/. Method text names ingredients as
{id} (rendered as "<qty> <name>") or {id:custom text}, so every mention of an
ingredient in the method carries its quantity from a single source of truth.
Standard library only.
"""
from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import urlsplit

SKILL = Path(__file__).resolve().parents[1]
ASSETS = SKILL / "assets"
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
REF = re.compile(r"\{([a-z0-9]+(?:-[a-z0-9]+)*)(?::([^{}]+))?\}")
LINK = re.compile(r"\[\[([a-z0-9]+(?:-[a-z0-9]+)*)\]\]")
BOLD = re.compile(r"\*\*(.+?)\*\*")
QUANTITY = re.compile(r"[0-9½¼¾⅓⅔⅛]|\b(?:pinch|dash|splash|taste)\b", re.IGNORECASE)
TEMPLATE_SLUG = "template"


class RecipeError(Exception):
    pass


# ---------------------------------------------------------------- configuration

def config() -> dict:
    path = Path(os.environ.get("AGENT_SKILLS_CONFIG", "~/.config/agent-skills/config.json")).expanduser()
    try:
        return json.loads(path.read_text()).get("recipes", {})
    except (OSError, ValueError):
        return {}


def library_path(explicit: str | None) -> Path:
    value = explicit or os.environ.get("RECIPES_LIBRARY") or config().get("library") or "~/Documents/recipes"
    return Path(value).expanduser().resolve()


# ---------------------------------------------------------------- loading and validation

def load(library: Path) -> tuple[list[dict], list[str], list[str]]:
    """Return recipes, errors and warnings for every recipes/*.json file."""
    errors: list[str] = []
    warnings: list[str] = []
    recipes: list[dict] = []
    for path in sorted((library / "recipes").glob("*.json")):
        try:
            recipe = json.loads(path.read_text())
        except ValueError as error:
            errors.append(f"{path.name}: invalid JSON: {error}")
            continue
        recipe["_file"] = path.name
        recipes.append(recipe)
    slugs = [r.get("slug") for r in recipes]
    known = set(slugs) | {TEMPLATE_SLUG}
    for recipe in recipes:
        validate(recipe, known, errors, warnings)
        if slugs.count(recipe.get("slug")) > 1:
            errors.append(f"{recipe['_file']}: duplicate slug {recipe.get('slug')!r}")
    return recipes, errors, warnings


def ingredient_items(recipe: dict) -> list[dict]:
    return [item for group in recipe.get("ingredients", []) for item in group.get("items", [])]


def validate(recipe: dict, known: set[str], errors: list[str], warnings: list[str],
             builtin: bool = False) -> None:
    where = recipe.get("_file", recipe.get("slug", "?"))
    for field in ("title", "slug", "ingredients", "method"):
        if not recipe.get(field):
            errors.append(f"{where}: missing {field!r}")
    slug = recipe.get("slug", "")
    if slug and not builtin and (not SLUG.match(slug) or slug == TEMPLATE_SLUG):
        errors.append(f"{where}: slug {slug!r} must be lowercase-hyphenated and not {TEMPLATE_SLUG!r}")
    if slug and not builtin and where != f"{slug}.json":
        warnings.append(f"{where}: file name should be {slug}.json")

    ids: dict[str, dict] = {}
    for item in ingredient_items(recipe):
        iid = item.get("id", "")
        if not SLUG.match(iid):
            errors.append(f"{where}: ingredient id {iid!r} must be lowercase-hyphenated")
        elif iid in ids:
            errors.append(f"{where}: duplicate ingredient id {iid!r}")
        ids[iid] = item
        if not item.get("name"):
            errors.append(f"{where}: ingredient {iid!r} has no name")
        if not item.get("qty") and "taste" not in (item.get("prep", "") + item.get("note", "")):
            errors.append(f"{where}: ingredient {iid!r} has no quantity (use prep 'to taste' if that is the amount)")
        if item.get("recipe") and item["recipe"] not in known:
            errors.append(f"{where}: ingredient {iid!r} links to unknown recipe {item['recipe']!r}")

    for section in recipe.get("sections", []):
        if "url" in section:
            url = section["url"]
            try:
                parsed = urlsplit(url) if isinstance(url, str) else None
                if not parsed or parsed.scheme != "https" or not parsed.hostname or parsed.username is not None:
                    raise ValueError
            except ValueError:
                errors.append(f"{where}: section link must be an HTTPS URL without credentials")

    used: set[str] = set()
    for number, step in enumerate(recipe.get("method", []), 1):
        text = step.get("text", "") if isinstance(step, dict) else str(step)
        for match in REF.finditer(text):
            iid, custom = match.group(1), match.group(2)
            if iid not in ids:
                errors.append(f"{where}: step {number} names unknown ingredient {{{iid}}}")
                continue
            used.add(iid)
            if custom is not None and not QUANTITY.search(custom):
                warnings.append(f"{where}: step {number} mentions {{{iid}:{custom}}} without a quantity")
        for match in LINK.finditer(text):
            if match.group(1) not in known:
                errors.append(f"{where}: step {number} links to unknown recipe [[{match.group(1)}]]")
    for iid in ids:
        if iid not in used:
            errors.append(f"{where}: ingredient {iid!r} is never used in the method; reference it as {{{iid}}}")


# ---------------------------------------------------------------- rendering

def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def mention(item: dict) -> str:
    qty = item.get("qty", "").strip()
    return f"{qty} {item['name']}".strip()


def inline(text: str, ids: dict[str, dict], titles: dict[str, str], prefix: str) -> str:
    """Escape text, then render {id}, {id:text}, [[slug]] and **bold**."""
    out = esc(text)

    def ref(match: re.Match) -> str:
        item = ids[match.group(1)]
        label = html.unescape(match.group(2)) if match.group(2) is not None else mention(item)
        return f'<span class="ing" data-ing="{esc(item["id"])}">{esc(label)}</span>'

    def link(match: re.Match) -> str:
        slug = match.group(1)
        return f'<a href="{prefix}{slug}/">{esc(titles.get(slug, slug))}</a>'

    # Escaping leaves braces, brackets and asterisks intact, so patterns still match.
    out = REF.sub(ref, out)
    out = LINK.sub(link, out)
    return BOLD.sub(r"<strong>\1</strong>", out)


def render_ingredients(recipe: dict, titles: dict[str, str], prefix: str) -> str:
    parts = []
    for group in recipe["ingredients"]:
        if group.get("group"):
            parts.append(f'<h3>{esc(group["group"])}</h3>')
        rows = []
        for item in group["items"]:
            name = esc(item["name"])
            if item.get("recipe"):
                name = f'<a href="{prefix}{esc(item["recipe"])}/">{name}</a>'
            bits = [f'<span class="qty">{esc(item["qty"])}</span> ' if item.get("qty") else "",
                    f'<span class="name">{name}</span>']
            if item.get("prep"):
                bits.append(f'<span class="prep">, {esc(item["prep"])}</span>')
            if item.get("optional"):
                bits.append(' <span class="tag">optional</span>')
            if item.get("note"):
                bits.append(f'<span class="note">{esc(item["note"])}</span>')
            rows.append(f'<li data-ing="{esc(item["id"])}"><label><input type="checkbox">'
                        f'<span class="text">{"".join(bits)}</span></label></li>')
        parts.append(f'<ul class="ing-list">{"".join(rows)}</ul>')
    return "\n".join(parts)


def render_method(recipe: dict, titles: dict[str, str], prefix: str) -> str:
    ids = {item["id"]: item for item in ingredient_items(recipe)}
    steps = []
    for step in recipe["method"]:
        step = step if isinstance(step, dict) else {"text": step}
        title = f'<strong class="step-title">{esc(step["title"])}.</strong> ' if step.get("title") else ""
        steps.append(f'<li><div class="step-body">{title}{inline(step["text"], ids, titles, prefix)}</div></li>')
    return "\n".join(steps)


def render_sections(recipe: dict, titles: dict[str, str], prefix: str) -> str:
    ids = {item["id"]: item for item in ingredient_items(recipe)}
    out = []
    for section in recipe.get("sections", []):
        items = "".join(f"<li>{inline(text, ids, titles, prefix)}</li>" for text in section.get("items", []))
        body = f"<ul>{items}</ul>" if items else ""
        if section.get("text"):
            body = f'<p>{inline(section["text"], ids, titles, prefix)}</p>' + body
        if section.get("url"):
            url = esc(section["url"])
            body += f'<p><a href="{url}">{url}</a></p>'
        out.append(f'<section class="extra"><h2>{esc(section["heading"])}</h2>{body}</section>')
    return "\n".join(out)


def meta_items(recipe: dict) -> str:
    labels = (("serves", "Serves"), ("makes", "Makes"), ("time", "Time"), ("difficulty", "Difficulty"))
    return "".join(f"<div><dt>{label}</dt><dd>{esc(recipe[key])}</dd></div>"
                   for key, label in labels if recipe.get(key))


def fill(template: str, values: dict[str, str]) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values.get(m.group(1), ""), template)


def render_recipe(recipe: dict, titles: dict[str, str], template: str) -> str:
    prefix = "../"
    tags = " · ".join(esc(t) for t in recipe.get("tags", []))
    return fill(template, {
        "title": esc(recipe["title"]),
        "slug": esc(recipe["slug"]),
        "summary": esc(recipe.get("summary", "")),
        "tags": tags,
        "meta": meta_items(recipe),
        "ingredients": render_ingredients(recipe, titles, prefix),
        "method": render_method(recipe, titles, prefix),
        "sections": render_sections(recipe, titles, prefix),
    })


def render_index(recipes: list[dict], template: str) -> str:
    cards = []
    for recipe in recipes:
        details = " · ".join(esc(recipe[k]) for k in ("serves", "makes", "time") if recipe.get(k))
        tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in recipe.get("tags", []))
        search = esc(" ".join([recipe["title"], recipe.get("summary", ""), *recipe.get("tags", []),
                               *(i["name"] for i in ingredient_items(recipe))]).lower())
        cards.append(f'<li class="card" data-search="{search}"><a href="{esc(recipe["slug"])}/">'
                     f'<h2>{esc(recipe["title"])}</h2><p>{esc(recipe.get("summary", ""))}</p>'
                     f'<p class="details">{details}</p><p class="tags">{tags}</p></a></li>')
    count = len(recipes)
    return fill(template, {"cards": "\n".join(cards), "count": f"{count} recipe{'s' if count != 1 else ''}"})


def build(library: Path, out: Path) -> list[str]:
    recipes, errors, warnings = load(library)
    template_recipe = json.loads((ASSETS / "template.json").read_text())
    validate(template_recipe, {r.get("slug") for r in recipes} | {TEMPLATE_SLUG}, errors, warnings, builtin=True)
    if errors:
        raise RecipeError("\n".join(errors))
    recipes.sort(key=lambda r: r["title"].lower())
    titles = {r["slug"]: r["title"] for r in recipes} | {TEMPLATE_SLUG: template_recipe["title"]}
    page = (ASSETS / "recipe.html").read_text()

    staging = out.with_name(out.name + ".new")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    for asset in ("style.css", "recipe.js"):
        shutil.copyfile(ASSETS / asset, staging / asset)
    (staging / "index.html").write_text(render_index(recipes, (ASSETS / "index.html").read_text()))
    for recipe in [*recipes, template_recipe]:
        folder = staging / recipe["slug"]
        folder.mkdir()
        (folder / "index.html").write_text(render_recipe(recipe, titles, page))
    if out.exists():
        shutil.rmtree(out)
    staging.rename(out)
    return warnings


# ---------------------------------------------------------------- CLI

def skeleton(slug: str, title: str) -> dict:
    return {
        "title": title, "slug": slug, "summary": "", "serves": "", "time": "", "tags": [],
        "ingredients": [{"group": "", "items": [
            {"id": "example", "qty": "100 g", "name": "example ingredient", "prep": "chopped"}]}],
        "method": [{"text": "Do something with {example}."}],
        "sections": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--library", help="recipe library directory (default from config)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("path", help="print the library directory")
    commands.add_parser("check", help="validate every recipe")
    new = commands.add_parser("new", help="create a recipe skeleton")
    new.add_argument("slug")
    new.add_argument("--title", required=True)
    build_cmd = commands.add_parser("build", help="validate and render the site")
    build_cmd.add_argument("--out", help="output directory (default <library>/site)")
    args = parser.parse_args(argv)
    library = library_path(args.library)

    if args.command == "path":
        print(library)
        return 0
    if args.command == "new":
        if not SLUG.match(args.slug) or args.slug == TEMPLATE_SLUG:
            parser.error("slug must be lowercase-hyphenated and not 'template'")
        path = library / "recipes" / f"{args.slug}.json"
        if path.exists():
            parser.error(f"{path} already exists")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(skeleton(args.slug, args.title), indent=2, ensure_ascii=False) + "\n")
        print(path)
        return 0
    if args.command == "check":
        _, errors, warnings = load(library)
        for line in warnings:
            print(f"warning: {line}", file=sys.stderr)
        for line in errors:
            print(f"error: {line}", file=sys.stderr)
        print("ok" if not errors else f"{len(errors)} error(s)")
        return 1 if errors else 0
    out = Path(args.out).expanduser().resolve() if args.out else library / "site"
    try:
        warnings = build(library, out)
    except RecipeError as error:
        for line in str(error).splitlines():
            print(f"error: {line}", file=sys.stderr)
        return 1
    for line in warnings:
        print(f"warning: {line}", file=sys.stderr)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
