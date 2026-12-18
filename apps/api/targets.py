"""Daily calorie and macro targets derived from a user's profile.

Uses the Mifflin-St Jeor equation for resting energy, an activity multiplier
for total daily energy expenditure (TDEE), and a goal-based adjustment.
Any value the user set by hand in `profile.custom_targets` wins.
"""
from typing import Optional

from models import ActivityLevel, GoalType

ACTIVITY_MULTIPLIER = {
    ActivityLevel.SEDENTARY: 1.2,
    ActivityLevel.LIGHTLY_ACTIVE: 1.375,
    ActivityLevel.MODERATELY_ACTIVE: 1.55,
    ActivityLevel.VERY_ACTIVE: 1.725,
    ActivityLevel.EXTRA_ACTIVE: 1.9,
}

# Calorie adjustment applied to TDEE for each goal.
GOAL_CALORIE_FACTOR = {
    GoalType.FAT_LOSS: 0.80,
    GoalType.MUSCLE_GAIN: 1.10,
    GoalType.STRENGTH: 1.05,
    GoalType.MAINTENANCE: 1.00,
    GoalType.GENERAL_HEALTH: 1.00,
}

# Protein in grams per kg of body weight for each goal.
GOAL_PROTEIN_G_PER_KG = {
    GoalType.FAT_LOSS: 2.0,
    GoalType.MUSCLE_GAIN: 1.8,
    GoalType.STRENGTH: 1.8,
    GoalType.MAINTENANCE: 1.6,
    GoalType.GENERAL_HEALTH: 1.4,
}

FAT_SHARE_OF_CALORIES = 0.25
FIBER_G_PER_1000_KCAL = 14
# Don't recommend intakes below these floors without professional supervision.
CALORIE_FLOOR = {"male": 1500, "female": 1200, "other": 1350}

REQUIRED_FIELDS = ("age", "height_cm", "weight_kg", "sex")
TARGET_KEYS = ("calories", "protein_g", "carbs_g", "fat_g", "fiber_g")


def _sex_key(sex: Optional[str]) -> str:
    s = (sex or "").strip().lower()
    return s if s in ("male", "female") else "other"


def missing_fields(profile) -> list[str]:
    return [f for f in REQUIRED_FIELDS if getattr(profile, f, None) in (None, "")]


def bmr_mifflin(weight_kg: float, height_cm: float, age: int, sex: Optional[str]) -> float:
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    # Mifflin-St Jeor sex constants; "other" uses the midpoint.
    return base + {"male": 5, "female": -161, "other": -78}[_sex_key(sex)]


def compute_targets(profile) -> dict:
    """Return targets plus how they were derived.

    `complete` is False when the profile lacks the fields needed for an estimate;
    in that case only custom targets (if any) are returned.
    """
    custom = {k: v for k, v in (profile.custom_targets or {}).items() if k in TARGET_KEYS and v is not None}
    missing = missing_fields(profile)
    if missing:
        return {
            "complete": False,
            "missing_fields": missing,
            "targets": custom,
            "bmr": None,
            "tdee": None,
            "custom_keys": sorted(custom),
        }

    activity = profile.activity_level or ActivityLevel.MODERATELY_ACTIVE
    goal = profile.goal or GoalType.GENERAL_HEALTH

    bmr = bmr_mifflin(profile.weight_kg, profile.height_cm, profile.age, profile.sex)
    tdee = bmr * ACTIVITY_MULTIPLIER[activity]
    calories = max(tdee * GOAL_CALORIE_FACTOR[goal], CALORIE_FLOOR[_sex_key(profile.sex)])

    protein_g = profile.weight_kg * GOAL_PROTEIN_G_PER_KG[goal]
    fat_g = calories * FAT_SHARE_OF_CALORIES / 9
    carbs_g = max((calories - protein_g * 4 - fat_g * 9) / 4, 0)

    targets = {
        "calories": round(calories),
        "protein_g": round(protein_g),
        "carbs_g": round(carbs_g),
        "fat_g": round(fat_g),
        "fiber_g": round(calories / 1000 * FIBER_G_PER_1000_KCAL),
    }
    targets.update(custom)
    return {
        "complete": True,
        "missing_fields": [],
        "targets": targets,
        "bmr": round(bmr),
        "tdee": round(tdee),
        "custom_keys": sorted(custom),
    }
