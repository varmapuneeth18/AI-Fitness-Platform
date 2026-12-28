"""The shared starter catalog: common foods, exercises and workout plans.

Seeded automatically on startup when the tables are empty (see bootstrap.py), so a
new database is usable right away. Foods beyond this list come from USDA FoodData
Central on demand (usda.py). Food values are per 100 g unless a serving is given,
in which case they're per serving and scaled to per 100 g when stored.
"""
from sqlalchemy.orm import Session

import models

FOODS = [
    {"name": "Chicken Breast (Raw)", "calories": 110, "protein": 23, "carbs": 0, "fat": 1.2},
    {"name": "Chicken Breast (Cooked)", "calories": 165, "protein": 31, "carbs": 0, "fat": 3.6},
    {"name": "White Rice (Cooked)", "calories": 130, "protein": 2.7, "carbs": 28, "fat": 0.3},
    {"name": "Brown Rice (Cooked)", "calories": 111, "protein": 2.6, "carbs": 23, "fat": 0.9},
    {"name": "Egg (Large)", "calories": 70, "protein": 6, "carbs": 0.5, "fat": 5, "serving_size_g": 50, "serving_unit": "large egg"},
    {"name": "Oats (Rolled, Dry)", "calories": 389, "protein": 16.9, "carbs": 66, "fat": 6.9},
    {"name": "Banana", "calories": 89, "protein": 1.1, "carbs": 23, "fat": 0.3},
    {"name": "Apple", "calories": 52, "protein": 0.3, "carbs": 14, "fat": 0.2},
    {"name": "Broccoli (Raw)", "calories": 34, "protein": 2.8, "carbs": 7, "fat": 0.4},
    {"name": "Spinach (Raw)", "calories": 23, "protein": 2.9, "carbs": 3.6, "fat": 0.4},
    {"name": "Olive Oil", "calories": 884, "protein": 0, "carbs": 0, "fat": 100},
    {"name": "Almonds", "calories": 579, "protein": 21, "carbs": 22, "fat": 50},
    {"name": "Whey Protein Powder", "calories": 370, "protein": 80, "carbs": 5, "fat": 3},
    {"name": "Salmon (Raw)", "calories": 208, "protein": 20, "carbs": 0, "fat": 13},
    {"name": "Potato (Boiled)", "calories": 87, "protein": 1.9, "carbs": 20, "fat": 0.1},
    {"name": "Sweet Potato (Boiled)", "calories": 86, "protein": 1.6, "carbs": 20, "fat": 0.1},
    {"name": "Greek Yogurt (Nonfat)", "calories": 59, "protein": 10, "carbs": 3.6, "fat": 0.4},
    {"name": "Milk (Whole)", "calories": 61, "protein": 3.2, "carbs": 4.8, "fat": 3.3},
    {"name": "Avocado", "calories": 160, "protein": 2, "carbs": 9, "fat": 15},
    {"name": "Pasta (Cooked)", "calories": 131, "protein": 5, "carbs": 25, "fat": 1.1},
]

EXERCISES = [
    # Chest
    ("Bench Press", "Chest", "Barbell"),
    ("Incline Bench Press", "Chest", "Barbell"),
    ("Dumbbell Bench Press", "Chest", "Dumbbell"),
    ("Incline Dumbbell Press", "Chest", "Dumbbell"),
    ("Push Up", "Chest", "Bodyweight"),
    ("Cable Fly", "Chest", "Cable"),
    ("Chest Dip", "Chest", "Bodyweight"),
    # Back
    ("Deadlift", "Back", "Barbell"),
    ("Barbell Row", "Back", "Barbell"),
    ("Dumbbell Row", "Back", "Dumbbell"),
    ("Pull Up", "Back", "Bodyweight"),
    ("Chin Up", "Back", "Bodyweight"),
    ("Lat Pulldown", "Back", "Cable"),
    ("Seated Cable Row", "Back", "Cable"),
    ("Face Pull", "Shoulders", "Cable"),
    # Shoulders
    ("Overhead Press", "Shoulders", "Barbell"),
    ("Dumbbell Shoulder Press", "Shoulders", "Dumbbell"),
    ("Lateral Raise", "Shoulders", "Dumbbell"),
    ("Rear Delt Fly", "Shoulders", "Dumbbell"),
    # Arms
    ("Barbell Curl", "Biceps", "Barbell"),
    ("Dumbbell Curl", "Biceps", "Dumbbell"),
    ("Hammer Curl", "Biceps", "Dumbbell"),
    ("Tricep Pushdown", "Triceps", "Cable"),
    ("Tricep Extension", "Triceps", "Cable"),
    ("Skull Crusher", "Triceps", "Barbell"),
    # Legs
    ("Squat", "Legs", "Barbell"),
    ("Front Squat", "Legs", "Barbell"),
    ("Romanian Deadlift", "Legs", "Barbell"),
    ("Leg Press", "Legs", "Machine"),
    ("Lunge", "Legs", "Dumbbell"),
    ("Bulgarian Split Squat", "Legs", "Dumbbell"),
    ("Leg Extension", "Legs", "Machine"),
    ("Leg Curl", "Legs", "Machine"),
    ("Hip Thrust", "Glutes", "Barbell"),
    ("Calf Raise", "Calves", "Machine"),
    ("Goblet Squat", "Legs", "Dumbbell"),
    # Core
    ("Plank", "Core", "Bodyweight"),
    ("Hanging Leg Raise", "Core", "Bodyweight"),
    ("Cable Crunch", "Core", "Cable"),
]

TEMPLATES = [
    {
        "name": "Full Body Beginner",
        "description": "3 days a week, alternating A and B. All major muscle groups each session.",
        "config": {
            "days_per_week": 3, "split": "Full Body", "target": "3 x 8-12",
            "sessions": [
                {"name": "Full Body A", "exercises": ["Squat", "Bench Press", "Dumbbell Row", "Plank"]},
                {"name": "Full Body B", "exercises": ["Deadlift", "Overhead Press", "Lat Pulldown", "Lunge"]},
            ],
        },
    },
    {
        "name": "Upper / Lower",
        "description": "4 days a week: upper body, lower body, repeat. Good next step after a beginner plan.",
        "config": {
            "days_per_week": 4, "split": "Upper/Lower", "target": "3-4 x 6-12",
            "sessions": [
                {"name": "Upper A", "exercises": ["Bench Press", "Barbell Row", "Overhead Press", "Lat Pulldown", "Dumbbell Curl", "Tricep Pushdown"]},
                {"name": "Lower A", "exercises": ["Squat", "Romanian Deadlift", "Leg Press", "Leg Curl", "Calf Raise"]},
                {"name": "Upper B", "exercises": ["Incline Dumbbell Press", "Pull Up", "Dumbbell Shoulder Press", "Seated Cable Row", "Lateral Raise", "Hammer Curl"]},
                {"name": "Lower B", "exercises": ["Deadlift", "Front Squat", "Bulgarian Split Squat", "Leg Extension", "Hanging Leg Raise"]},
            ],
        },
    },
    {
        "name": "Push / Pull / Legs",
        "description": "3 or 6 days a week. Each muscle group gets its own day.",
        "config": {
            "days_per_week": 6, "split": "PPL", "target": "3-4 x 8-12",
            "sessions": [
                {"name": "Push", "exercises": ["Bench Press", "Overhead Press", "Incline Dumbbell Press", "Lateral Raise", "Tricep Pushdown", "Skull Crusher"]},
                {"name": "Pull", "exercises": ["Deadlift", "Pull Up", "Barbell Row", "Face Pull", "Barbell Curl", "Hammer Curl"]},
                {"name": "Legs", "exercises": ["Squat", "Romanian Deadlift", "Leg Press", "Leg Curl", "Calf Raise", "Cable Crunch"]},
            ],
        },
    },
]


def seed(db: Session) -> dict:
    """Add whatever of the catalog is missing. Safe to run on every startup."""
    added = {"foods": 0, "exercises": 0, "templates": 0}

    if db.query(models.FoodItem).filter(models.FoodItem.created_by_user_id.is_(None)).count() == 0:
        for f in FOODS:
            serving = f.get("serving_size_g")
            scale = 100.0 / serving if serving else 1.0
            db.add(models.FoodItem(
                name=f["name"],
                calories_per_100g=round(f["calories"] * scale, 2),
                protein_per_100g=round(f["protein"] * scale, 2),
                carbs_per_100g=round(f["carbs"] * scale, 2),
                fat_per_100g=round(f["fat"] * scale, 2),
                serving_size_g=serving,
                serving_unit=f.get("serving_unit"),
            ))
            added["foods"] += 1

    # Exercises and plans are matched by name, so new catalog entries reach existing databases.
    have = {name.lower() for (name,) in db.query(models.Exercise.name).all()}
    for name, muscle, category in EXERCISES:
        if name.lower() not in have:
            db.add(models.Exercise(name=name, muscle_group=muscle, category=category))
            added["exercises"] += 1

    have_t = {name for (name,) in db.query(models.WorkoutTemplate.name).all()}
    for t in TEMPLATES:
        if t["name"] not in have_t:
            config = dict(t["config"])
            # The workout screen reads the set/rep target from each session.
            config["sessions"] = [{"target": config.get("target"), **s} for s in config["sessions"]]
            db.add(models.WorkoutTemplate(name=t["name"], description=t["description"], config=config))
            added["templates"] += 1

    db.commit()
    return added
