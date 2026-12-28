import os
import sys
import tempfile

# Point the app at a throwaway database before anything imports `database`.
# Defaults to a temp SQLite file; set TEST_DATABASE_URL to run against a scratch Postgres.
# Every test drops and recreates all tables, so never point it at real data.
_tmpdir = tempfile.mkdtemp(prefix="fitness-tests-")
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{_tmpdir}/test.db"
if os.environ["DATABASE_URL"].startswith("sqlite"):
    os.environ.pop("SECRET_KEY", None)
else:
    os.environ.setdefault("SECRET_KEY", "test-only-secret")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Never call real external services from tests; tests that need them install fakes.
os.environ.pop("USDA_API_KEY", None)

import pytest
from fastapi.testclient import TestClient

import database
import models
import main


@pytest.fixture(autouse=True)
def fresh_db():
    models.Base.metadata.drop_all(bind=database.engine)
    models.Base.metadata.create_all(bind=database.engine)
    db = database.SessionLocal()
    db.add_all([
        models.FoodItem(name="Chicken Breast", calories_per_100g=165, protein_per_100g=31,
                        carbs_per_100g=0, fat_per_100g=3.6),
        models.FoodItem(name="Egg", calories_per_100g=155, protein_per_100g=13, carbs_per_100g=1.1,
                        fat_per_100g=11, fiber_per_100g=0, serving_size_g=50, serving_unit="large egg"),
        models.FoodItem(name="100% Oats", calories_per_100g=389, protein_per_100g=17, carbs_per_100g=66,
                        fat_per_100g=7, fiber_per_100g=10.6),
    ])
    db.add_all([
        models.Exercise(name="Squat", muscle_group="Legs", category="Barbell"),
        models.Exercise(name="Bench Press", muscle_group="Chest", category="Barbell"),
        models.Exercise(name="Pull Up", muscle_group="Back", category="Bodyweight"),
    ])
    db.add(models.WorkoutTemplate(name="Full Body Beginner", description="A/B", config={
        "sessions": [
            {"name": "Full Body A", "exercises": ["Squat", "Bench Press", "Not In DB"]},
            {"name": "Full Body B", "exercises": ["Squat", "Pull Up"]},
        ]
    }))
    db.commit()
    db.close()
    yield


@pytest.fixture
def client():
    return TestClient(main.app)


def register(client, email="lifter@example.com", password="correct-horse"):
    r = client.post("/register", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return register(client)
