# Recipes (meals.plan): fidune.recipes.v1

```json
{"format": "fidune.recipes.v1", "note": "...", "recipes": [
 {"id": "lentil-dal", "title": "...", "cuisine": "...", "minutes": 35, "servings": 4,
  "tags": ["vegetarian", "vegan", "pescatarian"], "contains": [],
  "ingredients": [{"item": "red lentils", "qty": 300, "unit": "g", "aisle": "dry goods"}],
  "steps": ["...", "Cool and refrigerate within 2 hours. Keeps 4 days in the fridge."]}]}
```

- `contains` must list every allergen in the ingredients, from: `milk`, `egg`, `peanut`, `tree_nut`, `soy`,
  `wheat_gluten`, `fish`, `shellfish`, `sesame`. Soy sauce is soy and wheat; pesto is milk and often nuts. The
  planner removes a recipe whose `contains` meets a saved allergy, so a missing tag is a safety bug.
- `tags` lists every diet it suits: a vegan recipe is also `vegetarian` and `pescatarian`.
- Quantities are whole numbers. Storage times, protein per serving or other facts go in the steps as text.
- Food safety in steps: cook meat and fish through, cool and refrigerate within 2 hours, conservative fridge days
  (fish 2, most cooked dishes 3 to 4), reheat until steaming hot.
- Short recipe ids: each id is listed in the on-device tool description.
