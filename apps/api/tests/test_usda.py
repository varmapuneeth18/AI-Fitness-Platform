"""USDA fallback in food search, with a stand-in for the USDA API (no network)."""
import pytest
import requests

import usda


def usda_food(fdc_id, name, kcal, protein=10, energy_number="208"):
    return {
        "fdcId": fdc_id, "description": name, "dataType": "SR Legacy",
        "foodNutrients": [
            {"nutrientNumber": energy_number, "unitName": "KCAL", "value": kcal},
            {"nutrientNumber": "268", "unitName": "kJ", "value": kcal * 4.184},
            {"nutrientNumber": "203", "unitName": "G", "value": protein},
            {"nutrientNumber": "205", "unitName": "G", "value": 40},
            {"nutrientNumber": "204", "unitName": "G", "value": 3},
            {"nutrientNumber": "307", "unitName": "MG", "value": 450},
        ],
    }


@pytest.fixture
def fake_usda(monkeypatch):
    calls = []

    def install(foods=None, error=None):
        def fetch(query, page_size):
            calls.append(query)
            if error:
                raise error
            return {"foods": foods or []}
        monkeypatch.setenv("USDA_API_KEY", "test")
        monkeypatch.setattr(usda, "_fetch", fetch)
        monkeypatch.setattr(usda, "_searched", set())
        return calls
    return install


def test_parse_food():
    p = usda.parse_food(usda_food(123, "BREAD, WHOLE WHEAT", 254, energy_number="958"))
    assert p["name"] == "Bread, whole wheat" and p["calories_per_100g"] == 254
    assert p["sodium_mg_per_100g"] == 450 and p["external_id"] == "123" and p["source"] == "usda"
    assert usda.parse_food({"fdcId": 1, "description": "No energy", "foodNutrients": []}) is None


def test_search_falls_back_to_usda_and_caches(client, auth, fake_usda):
    calls = fake_usda([usda_food(1, "Bread, whole wheat", 254), usda_food(2, "Bread, pita, whole wheat", 262)])
    r = client.get("/nutrition/search?q=whole wheat bread", headers=auth)
    assert [f["name"] for f in r.json()] == ["Bread, whole wheat", "Bread, pita, whole wheat"]
    bread = r.json()[0]
    assert bread["calories_per_100g"] == 254 and not bread["is_custom"]

    # Stored once: a repeat search doesn't call USDA again, and the food can be logged.
    client.get("/nutrition/search?q=whole wheat bread", headers=auth)
    assert calls == ["whole wheat bread"]
    logged = client.post("/nutrition/log", headers=auth, json={"food_item_id": bread["id"], "quantity_g": 50})
    assert logged.json()["calories"] == 127
    # Found by the plain local search afterwards.
    assert client.get("/nutrition/search?q=pita", headers=auth).json()[0]["name"] == "Bread, pita, whole wheat"


def test_enough_local_results_skip_usda(client, auth, fake_usda):
    calls = fake_usda([usda_food(9, "x", 1)])
    for i in range(5):
        client.post("/nutrition/foods", headers=auth, json={"name": f"Rice cake {i}", "serving_size_g": 10, "calories": 40})
    client.get("/nutrition/search?q=rice cake", headers=auth)
    assert calls == []


def test_usda_failure_falls_back_to_local(client, auth, fake_usda):
    fake_usda(error=requests.ConnectionError("down"))
    r = client.get("/nutrition/search?q=chicken", headers=auth)
    assert r.status_code == 200 and [f["name"] for f in r.json()] == ["Chicken Breast"]


def test_no_key_no_lookup(client, auth, monkeypatch):
    monkeypatch.delenv("USDA_API_KEY", raising=False)
    monkeypatch.setattr(usda, "_fetch", lambda *a: pytest.fail("should not call USDA"))
    assert client.get("/nutrition/search?q=quinoa", headers=auth).json() == []
