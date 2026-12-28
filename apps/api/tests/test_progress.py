from datetime import date, timedelta

from conftest import register


def iso(days_ago):
    return (date.today() - timedelta(days=days_ago)).isoformat()


def test_summary_empty(client, auth):
    r = client.get("/progress/summary", headers=auth)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["profile_complete"] is False and s["logging_streak"] == 0
    assert s["weight"]["latest"] is None and s["weight"]["change_kg"] is None
    assert len(s["daily_food"]) == 30 and s["this_week"]["workouts"] == 0
    assert s["lifts"] == [] and s["planned_workout"] is None


def test_summary_with_data(client, auth):
    client.patch("/profile", headers=auth, json={"age": 30, "height_cm": 180, "weight_kg": 80, "sex": "male"})
    egg = client.get("/nutrition/search?q=egg", headers=auth).json()[0]["id"]
    for ago in (0, 1, 2, 5):
        client.post("/nutrition/log", headers=auth, json={"food_item_id": egg, "servings": 2, "date": iso(ago)})
    for ago, kg in ((20, 82.0), (10, 81.0), (0, 80.0)):
        client.post("/body/weight", headers=auth, json={"weight_kg": kg, "date": iso(ago)})
    squat = client.get("/workouts/exercises?q=squat", headers=auth).json()[0]["id"]
    for ago, kg in ((9, 100), (2, 110)):
        client.post("/workouts/log", headers=auth, json={"date": iso(ago), "logs": [
            {"exercise_id": squat, "sets": [{"weight": kg, "reps": 5}]}]})

    s = client.get(f"/progress/summary?today={iso(0)}&days=30", headers=auth).json()
    assert s["profile_complete"] and s["logging_streak"] == 3
    assert s["this_week"] == {"workouts": 1, "volume_kg": 550, "sets": 1, "days_logged": 4,
                              "avg_calories": 155, "avg_protein": 13}
    assert s["last_week"]["workouts"] == 1
    assert s["food_today"]["totals"]["calories"] == 155
    assert s["weight"]["latest"]["weight_kg"] == 80
    assert [p["weight_kg"] for p in s["weight"]["points"]] == [82, 81, 80]
    assert s["weight"]["change_kg"] == -2
    assert s["daily_food"][-1]["calories"] == 155 and s["daily_food"][-4]["calories"] is None
    lift = s["lifts"][0]
    assert lift["name"] == "Squat" and lift["sessions"] == 2
    assert lift["best_e1rm"] == round(110 * (1 + 5 / 30), 1) and lift["change_e1rm"] > 0
    assert len(s["recent_workouts"]) == 2 and s["recent_workouts"][0]["volume_kg"] == 550

    # Another user sees none of it.
    other = register(client, "other@example.com")
    o = client.get("/progress/summary", headers=other).json()
    assert o["this_week"]["workouts"] == 0 and o["lifts"] == [] and o["weight"]["points"] == []


def test_catalog_seed_is_idempotent(client):
    import catalog, database, models
    db = database.SessionLocal()
    first = catalog.seed(db)
    assert first["exercises"] > 30 and first["templates"] == 2  # conftest already has 1 plan + 3 exercises
    assert catalog.seed(db) == {"foods": 0, "exercises": 0, "templates": 0}
    names = {n for (n,) in db.query(models.Exercise.name).all()}
    for t in catalog.TEMPLATES:
        for s in t["config"]["sessions"]:
            assert set(s["exercises"]) <= names, (t["name"], set(s["exercises"]) - names)
    db.close()
