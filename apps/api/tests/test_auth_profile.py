from datetime import date, timedelta

from conftest import register
import targets


def test_register_and_login(client):
    register(client, "Mixed@Example.com", "a-long-password")
    r = client.post("/token", data={"username": "mixed@example.com", "password": "a-long-password"})
    assert r.status_code == 200
    assert client.post("/token", data={"username": "mixed@example.com", "password": "wrong-pass"}).status_code == 401


def test_register_rejects_duplicate_and_bad_input(client):
    register(client, "a@example.com")
    assert client.post("/register", json={"email": "A@example.com", "password": "12345678"}).status_code == 400
    assert client.post("/register", json={"email": "not-an-email", "password": "12345678"}).status_code == 422
    assert client.post("/register", json={"email": "b@example.com", "password": "short"}).status_code == 422


def test_long_password_does_not_crash(client):
    # bcrypt reads 72 bytes; this used to raise a 500.
    register(client, "long@example.com", "x" * 100)


def test_endpoints_require_auth(client):
    for path in ("/profile", "/nutrition/day", "/workouts/today", "/body/weight", "/nutrition/search?q=egg"):
        assert client.get(path).status_code == 401, path


def test_profile_targets_flow(client, auth):
    t = client.get("/profile/targets", headers=auth).json()
    assert t["complete"] is False and set(t["missing_fields"]) == {"age", "height_cm", "weight_kg", "sex"}
    assert client.get("/profile", headers=auth).json()["onboarding_complete"] is False

    r = client.patch("/profile", headers=auth, json={
        "age": 30, "height_cm": 180, "weight_kg": 80, "sex": "male",
        "activity_level": "moderately_active", "goal": "fat_loss",
    })
    assert r.status_code == 200 and r.json()["onboarding_complete"] is True

    t = client.get("/profile/targets", headers=auth).json()
    # Mifflin-St Jeor: 10*80 + 6.25*180 - 5*30 + 5 = 1780; x1.55 = 2759; x0.8 = 2207
    assert t["bmr"] == 1780 and t["tdee"] == 2759
    assert t["targets"]["calories"] == 2207
    assert t["targets"]["protein_g"] == 160  # 2.0 g/kg on a cut

    # A hand-set target overrides the computed one; null clears it.
    client.patch("/profile", headers=auth, json={"custom_targets": {"calories": 2000}})
    t = client.get("/profile/targets", headers=auth).json()
    assert t["targets"]["calories"] == 2000 and t["custom_keys"] == ["calories"]
    client.patch("/profile", headers=auth, json={"custom_targets": None})
    assert client.get("/profile/targets", headers=auth).json()["targets"]["calories"] == 2207


def test_profile_validation(client, auth):
    assert client.patch("/profile", headers=auth, json={"age": 5}).status_code == 422
    assert client.patch("/profile", headers=auth, json={"sex": "robot"}).status_code == 422
    assert client.patch("/profile", headers=auth, json={"goal": "get_huge"}).status_code == 422


def test_calorie_floor():
    class P:
        age, height_cm, weight_kg, sex = 60, 150, 45, "female"
        activity_level = goal = custom_targets = None
    P.goal = targets.GoalType.FAT_LOSS
    P.activity_level = targets.ActivityLevel.SEDENTARY
    assert targets.compute_targets(P)["targets"]["calories"] == 1200


def test_weight_log_updates_profile(client, auth):
    client.patch("/profile", headers=auth, json={"weight_kg": 80})
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    week_ago = (date.today() - timedelta(days=7)).isoformat()

    assert client.post("/body/weight", headers=auth, json={"weight_kg": 79.5, "date": yesterday}).status_code == 200
    assert client.get("/profile", headers=auth).json()["weight_kg"] == 80  # today's entry from the profile edit is newer
    # Back-filling an older weigh-in must not overwrite the current weight.
    client.post("/body/weight", headers=auth, json={"weight_kg": 82, "date": week_ago})
    assert client.get("/profile", headers=auth).json()["weight_kg"] == 80
    # Same day replaces rather than duplicates.
    client.post("/body/weight", headers=auth, json={"weight_kg": 79})
    entries = client.get("/body/weight", headers=auth).json()
    assert [e["weight_kg"] for e in entries] == [82, 79.5, 79]
    assert client.get("/profile", headers=auth).json()["weight_kg"] == 79

    future = (date.today() + timedelta(days=2)).isoformat()
    assert client.post("/body/weight", headers=auth, json={"weight_kg": 70, "date": future}).status_code == 400

    other = register(client, "other@example.com")
    assert client.delete(f"/body/weight/{entries[0]['id']}", headers=other).status_code == 404
    assert client.delete(f"/body/weight/{entries[0]['id']}", headers=auth).status_code == 204


def test_legacy_mixed_case_account_still_logs_in(client):
    # Accounts created before emails were lower-cased on register.
    import auth, database, models
    db = database.SessionLocal()
    db.add(models.User(email="Old.User@Example.com", hashed_password=auth.get_password_hash("old-password")))
    db.commit()
    db.close()
    r = client.post("/token", data={"username": "old.user@example.com", "password": "old-password"})
    assert r.status_code == 200
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/profile", headers=headers).json()["email"] == "Old.User@Example.com"
    # And the same address can't be registered again in another case.
    assert client.post("/register", json={"email": "old.user@example.com", "password": "12345678"}).status_code == 400
