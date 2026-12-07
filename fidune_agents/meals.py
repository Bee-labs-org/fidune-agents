"""Meal plans and shopping lists from a creator's recipe library.

Allergens, diet and dislikes are filters applied here, in code. The model chooses when to make a
plan and how to talk about it; it never decides whether a recipe is safe for an allergy.
"""

from __future__ import annotations

ALLERGEN_WORDS = {
    "milk": ["milk", "dairy", "lactose", "cheese", "butter", "yogurt", "yoghurt", "cream"],
    "egg": ["egg", "eggs"],
    "peanut": ["peanut", "peanuts"],
    "tree_nut": ["tree nut", "nuts", "almond", "cashew", "walnut", "pecan", "hazelnut", "pistachio"],
    "soy": ["soy", "soya", "tofu", "edamame"],
    "wheat_gluten": ["wheat", "gluten", "coeliac", "celiac"],
    "fish": ["fish", "salmon", "tuna", "cod"],
    "shellfish": ["shellfish", "shrimp", "prawn", "crab", "lobster"],
    "sesame": ["sesame", "tahini"],
}
DIETS = {"vegetarian", "vegan", "pescatarian"}


def allergens_from_text(text: str) -> set[str]:
    t = text.lower()
    return {key for key, words in ALLERGEN_WORDS.items() if any(w in t for w in words)}


def plan(recipes: list[dict], days: int, allergies: str = "", diet: str = "", dislikes: str = "",
         max_minutes: int | None = None) -> dict:
    if not 1 <= days <= 7:
        raise ValueError("days is a number from 1 to 7")
    avoid = allergens_from_text(allergies)
    diet = diet.strip().lower()
    disliked = [w.strip().lower() for w in dislikes.replace(";", ",").split(",") if w.strip()]
    ok = []
    for r in sorted(recipes, key=lambda r: r["id"]):
        if avoid & set(r.get("contains", [])):
            continue
        if diet in DIETS and diet not in r.get("tags", []):
            continue
        names = " ".join(i["item"].lower() for i in r["ingredients"])
        if any(d in names or d in r["title"].lower() for d in disliked):
            continue
        if max_minutes and r.get("minutes", 0) > max_minutes:
            continue
        ok.append(r)
    notes = []
    if not ok:
        return {"days": [], "notes": ["No recipe in this library fits those needs. The creator's library is small; "
                                      "ask the creator for more options."], "avoided_allergens": sorted(avoid)}
    if len(ok) < days:
        notes.append(f"Only {len(ok)} recipes fit, so some repeat.")
    chosen = [ok[i % len(ok)] for i in range(days)]
    return {"days": [{"day": i + 1, "recipe_id": r["id"], "title": r["title"], "minutes": r.get("minutes")}
                     for i, r in enumerate(chosen)],
            "notes": notes, "avoided_allergens": sorted(avoid), "diet": diet or "any"}


def shopping_list(meal_plan: dict, recipes: list[dict], servings: int = 2) -> dict:
    by_id = {r["id"]: r for r in recipes}
    totals: dict[tuple[str, str, str], float] = {}
    for d in meal_plan.get("days", []):
        r = by_id[d["recipe_id"]]
        scale = servings / r.get("servings", 2)
        for ing in r["ingredients"]:
            key = (ing.get("aisle", "other"), ing["item"], ing.get("unit", ""))
            totals[key] = totals.get(key, 0) + ing.get("qty", 0) * scale
    aisles: dict[str, list[str]] = {}
    for (aisle, item, unit), qty in sorted(totals.items()):
        amount = f"{round(qty, 1):g} {unit}".strip() if qty else ""
        aisles.setdefault(aisle, []).append(f"{item} {amount}".strip())
    return {"servings": servings, "aisles": aisles}
