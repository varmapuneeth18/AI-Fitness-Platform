"""Food lookups in USDA FoodData Central, for foods that aren't in the local database.

Results are stored as shared foods (source "usda", external_id = FDC id), so each
USDA food is fetched once and then found by the normal local search. Needs
USDA_API_KEY (a free key from https://fdc.nal.usda.gov/api-key-signup). Without
it, or if USDA is slow or down, search just returns local results.
"""
import logging
import os
from typing import List, Optional

import requests
from sqlalchemy.orm import Session

import models

log = logging.getLogger(__name__)

SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
# Generic foods with per-100 g values. Survey (FNDDS) covers mixed dishes people
# actually eat (pizza, burrito, stir fry). Branded foods are left out: hundreds of
# near-duplicates per query.
DATA_TYPES = ["Foundation", "SR Legacy", "Survey (FNDDS)"]
TIMEOUT_S = 6

# USDA nutrient numbers -> our per-100 g columns.
NUTRIENTS = {
    "203": "protein_per_100g",
    "204": "fat_per_100g",
    "205": "carbs_per_100g",
    "291": "fiber_per_100g",
    "269": "sugar_per_100g",
    "307": "sodium_mg_per_100g",
}
# Energy in kcal: 208 is standard; Foundation foods sometimes only carry the Atwater values.
ENERGY_NUMBERS = ("208", "958", "957")

_searched: set = set()  # Queries already fetched by this process.


def enabled() -> bool:
    return bool(os.getenv("USDA_API_KEY"))


def _fetch(query: str, page_size: int) -> dict:
    resp = requests.post(
        SEARCH_URL,
        params={"api_key": os.environ["USDA_API_KEY"]},
        json={"query": query, "dataType": DATA_TYPES, "pageSize": page_size},
        timeout=TIMEOUT_S,
    )
    resp.raise_for_status()
    return resp.json()


def _tidy_name(description: str) -> str:
    # Some older USDA data sets use ALL CAPS names.
    return description.capitalize() if description.isupper() else description


def parse_food(food: dict) -> Optional[dict]:
    """USDA search result -> FoodItem fields, or None if it lacks calories."""
    values = {}
    energy = {}
    for n in food.get("foodNutrients", []):
        number = str(n.get("nutrientNumber", ""))
        value = n.get("value")
        if value is None:
            continue
        if number in NUTRIENTS:
            values[NUTRIENTS[number]] = round(float(value), 3)
        elif number in ENERGY_NUMBERS and str(n.get("unitName", "")).upper() == "KCAL":
            energy[number] = float(value)
    kcal = next((energy[k] for k in ENERGY_NUMBERS if k in energy), None)
    if kcal is None or not food.get("fdcId") or not food.get("description"):
        return None
    return {
        "name": _tidy_name(food["description"].strip())[:200],
        "calories_per_100g": round(kcal, 2),
        "protein_per_100g": values.get("protein_per_100g", 0.0),
        "carbs_per_100g": values.get("carbs_per_100g", 0.0),
        "fat_per_100g": values.get("fat_per_100g", 0.0),
        "fiber_per_100g": values.get("fiber_per_100g"),
        "sugar_per_100g": values.get("sugar_per_100g"),
        "sodium_mg_per_100g": values.get("sodium_mg_per_100g"),
        "source": "usda",
        "external_id": str(food["fdcId"]),
    }


def search_and_store(db: Session, query: str, limit: int = 10) -> List[models.FoodItem]:
    """Fetch matching USDA foods, store any new ones, and return them in USDA's order."""
    key = query.strip().lower()
    if not enabled() or len(key) < 3 or key in _searched:
        return []
    try:
        data = _fetch(key, limit)
    except (requests.RequestException, ValueError) as e:
        log.warning("USDA search failed for %r: %s", key, e)
        return []
    _searched.add(key)

    parsed = [p for p in (parse_food(f) for f in data.get("foods", [])) if p]
    if not parsed:
        return []
    ids = [p["external_id"] for p in parsed]
    existing = {
        f.external_id: f for f in db.query(models.FoodItem)
        .filter(models.FoodItem.source == "usda", models.FoodItem.external_id.in_(ids)).all()
    }
    out = []
    for p in parsed:
        item = existing.get(p["external_id"])
        if item is None:
            item = models.FoodItem(**p)
            db.add(item)
            existing[p["external_id"]] = item
        out.append(item)
    db.commit()
    return out
