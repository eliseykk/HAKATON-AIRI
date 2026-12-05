import json
from math import isfinite
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_name("nutrition_data.json").read_text(encoding="utf-8"))
KEYS = ("kcal", "protein_g", "fat_g", "carbs_g")


def calculate_nutrition(masses):
    rows = []
    for name, mass in masses.items():
        if mass is None:
            continue
        if not isfinite(mass) or not 0 <= mass <= 100_000:
            raise ValueError("Укажите массу от 0 до 100 000 г.")
        entry = CATALOG[name]
        per_100g = {key: entry[key] for key in KEYS}
        rows.append({
            "class": name,
            "mass_g": mass,
            "per_100g": per_100g,
            "source": f"https://fdc.nal.usda.gov/food-details/{entry['fdc_id']}/nutrients",
            "values": {key: per_100g[key] * mass / 100 for key in KEYS},
        })
    if not rows:
        return None
    total = {key: round(sum(row["values"][key] for row in rows), 2) for key in KEYS}
    for row in rows:
        row["values"] = {key: round(value, 2) for key, value in row["values"].items()}
    return {"items": rows, "total": total}
