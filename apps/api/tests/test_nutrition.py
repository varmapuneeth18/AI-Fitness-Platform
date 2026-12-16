from datetime import date, timedelta

from conftest import register


def food_id(client, auth, q):
    return client.get(f"/nutrition/search?q={q}", headers=auth).json()[0]["id"]


def test_search_escapes_wildcards(client, auth):
    assert [f["name"] for f in client.get("/nutrition/search?q=100%", headers=auth).json()] == ["100% Oats"]
    assert client.get("/nutrition/search?q=_", headers=auth).json() == []


def test_log_edit_delete_and_day_totals(client, auth):
    client.patch("/profile", headers=auth, json={"age": 30, "height_cm": 180, "weight_kg": 80, "sex": "male"})
    chicken = food_id(client, auth, "chicken")
    egg = food_id(client, auth, "egg")

    r = client.post("/nutrition/log", headers=auth, json={"food_item_id": chicken, "quantity_g": 200, "meal_type": "lunch"})
    assert r.status_code == 201
    log = r.json()
    assert log["meal_type"] == "Lunch" and log["calories"] == 330 and log["protein"] == 62

    # Servings use the food's serving size; no amount means one serving.
    r = client.post("/nutrition/log", headers=auth, json={"food_item_id": egg, "servings": 2, "meal_type": "Breakfast"})
    assert r.json()["quantity_g"] == 100
    r = client.post("/nutrition/log", headers=auth, json={"food_item_id": egg})
    assert r.json()["quantity_g"] == 50
    # A food without a serving size can't be logged by servings.
    assert client.post("/nutrition/log", headers=auth, json={"food_item_id": chicken, "servings": 1}).status_code == 400

    day = client.get("/nutrition/day", headers=auth).json()
    assert day["totals"]["calories"] == round(330 + 155 + 77.5, 1)
    assert [e["food_item"]["name"] for e in day["meals"]["Breakfast"]] == ["Egg"]
    assert len(day["meals"]["Snack"]) == 1
    assert day["targets_complete"] is True
    assert day["remaining"]["calories"] == round(day["targets"]["calories"] - day["totals"]["calories"], 1)

    r = client.patch(f"/nutrition/log/{log['id']}", headers=auth, json={"quantity_g": 100, "meal_type": "dinner"})
    assert r.json()["calories"] == 165 and r.json()["meal_type"] == "Dinner"
    assert client.delete(f"/nutrition/log/{log['id']}", headers=auth).status_code == 204
    assert client.delete(f"/nutrition/log/{log['id']}", headers=auth).status_code == 404
    assert len(client.get("/nutrition/today", headers=auth).json()) == 2


def test_dates(client, auth):
    egg = food_id(client, auth, "egg")
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=2)).isoformat()
    client.post("/nutrition/log", headers=auth, json={"food_item_id": egg, "date": yesterday})
    assert client.post("/nutrition/log", headers=auth, json={"food_item_id": egg, "date": tomorrow}).status_code == 400
    assert client.get("/nutrition/day", headers=auth).json()["totals"]["calories"] == 0
    assert client.get(f"/nutrition/day?date={yesterday}", headers=auth).json()["totals"]["calories"] == 77.5


def test_bad_meal_type(client, auth):
    egg = food_id(client, auth, "egg")
    assert client.post("/nutrition/log", headers=auth, json={"food_item_id": egg, "meal_type": "Brunch"}).status_code == 422


def test_custom_foods_are_private(client, auth):
    r = client.post("/nutrition/foods", headers=auth, json={
        "name": "Mom's Protein Bar", "serving_size_g": 60, "serving_unit": "bar",
        "calories": 240, "protein_g": 20, "carbs_g": 24, "fat_g": 8,
    })
    assert r.status_code == 201
    bar = r.json()
    assert bar["is_custom"] and bar["calories_per_100g"] == 400

    logged = client.post("/nutrition/log", headers=auth, json={"food_item_id": bar["id"]}).json()
    assert logged["calories"] == 240 and logged["quantity_g"] == 60

    other = register(client, "other@example.com")
    assert client.get("/nutrition/search?q=protein bar", headers=other).json() == []
    assert client.post("/nutrition/log", headers=other, json={"food_item_id": bar["id"]}).status_code == 404
    assert client.patch(f"/nutrition/log/{logged['id']}", headers=other, json={"quantity_g": 1}).status_code == 404


def test_recent_foods(client, auth):
    egg, chicken = food_id(client, auth, "egg"), food_id(client, auth, "chicken")
    for f in (egg, chicken, egg):
        client.post("/nutrition/log", headers=auth, json={"food_item_id": f, "quantity_g": 50})
    assert [f["name"] for f in client.get("/nutrition/recent", headers=auth).json()] == ["Egg", "Chicken Breast"]


def test_analyze_image_is_flagged_mock(client, auth):
    r = client.post("/nutrition/analyze-image", headers=auth, files={"file": ("a.jpg", b"x", "image/jpeg")})
    assert r.status_code == 200 and r.json()["mock"] is True
    assert client.post("/nutrition/analyze-image", files={"file": ("a.jpg", b"x", "image/jpeg")}).status_code == 401


def test_client_local_date_ahead_of_server_is_accepted(client, auth):
    # A user east of UTC can be a day ahead of the server's clock.
    egg = food_id(client, auth, "egg")
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert client.post("/nutrition/log", headers=auth, json={"food_item_id": egg, "date": tomorrow}).status_code == 201
    assert client.get(f"/nutrition/day?date={tomorrow}", headers=auth).json()["totals"]["calories"] == 77.5
