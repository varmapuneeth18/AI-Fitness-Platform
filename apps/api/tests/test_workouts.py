from datetime import date, timedelta

from conftest import register


def exercise_ids(client, auth):
    return {e["name"]: e["id"] for e in client.get("/workouts/exercises", headers=auth).json()}


def test_plan_rotation_and_last_time(client, auth):
    assert client.get("/workouts/today", headers=auth).json() is None
    assert client.post("/workouts/plan", headers=auth, json={"template_id": 1}).status_code == 200

    today = client.get("/workouts/today", headers=auth).json()
    assert today["session_name"] == "Full Body A" and today["template_session_index"] == 0
    assert [e["name"] for e in today["exercises"]] == ["Squat", "Bench Press"]
    assert today["unresolved_exercises"] == ["Not In DB"]
    assert today["completed_today"] is False

    ids = exercise_ids(client, auth)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    r = client.post("/workouts/log", headers=auth, json={
        "template_session_index": 0, "date": yesterday,
        "logs": [{"exercise_id": ids["Squat"], "sets": [{"weight": 100, "reps": 5}, {"weight": 0, "reps": 0}]}],
    })
    assert r.status_code == 201
    session = r.json()["session"]
    assert session["name"] == "Full Body A" and session["total_sets"] == 1  # empty row dropped

    # Yesterday was A, so today is B, with last time's squat sets as a hint.
    today = client.get("/workouts/today", headers=auth).json()
    assert today["session_name"] == "Full Body B" and today["completed_today"] is False
    squat = next(e for e in today["exercises"] if e["name"] == "Squat")
    assert squat["last_time"]["sets"] == [{"weight": 100, "reps": 5, "rpe": None}]

    client.post("/workouts/log", headers=auth, json={
        "template_session_index": 1, "logs": [{"exercise_id": ids["Pull Up"], "sets": [{"reps": 8}]}],
    })
    today = client.get("/workouts/today", headers=auth).json()
    assert today["session_name"] == "Full Body B" and today["completed_today"] is True


def test_log_validation(client, auth):
    ids = exercise_ids(client, auth)
    # Free workout with no plan is allowed.
    r = client.post("/workouts/log", headers=auth, json={"logs": [{"exercise_id": ids["Squat"], "sets": [{"weight": 60, "reps": 10}]}]})
    assert r.status_code == 201 and r.json()["session"]["name"] == "Workout"
    assert client.post("/workouts/log", headers=auth, json={"logs": [{"exercise_id": -1, "sets": [{"reps": 5}]}]}).status_code == 400
    assert client.post("/workouts/log", headers=auth, json={"logs": [{"exercise_id": ids["Squat"], "sets": [{"reps": 0}]}]}).status_code == 400
    tomorrow = (date.today() + timedelta(days=2)).isoformat()
    assert client.post("/workouts/log", headers=auth, json={
        "date": tomorrow, "logs": [{"exercise_id": ids["Squat"], "sets": [{"reps": 5}]}]}).status_code == 400


def test_history_edit_delete_and_ownership(client, auth):
    ids = exercise_ids(client, auth)
    sid = client.post("/workouts/log", headers=auth, json={
        "name": "Leg day", "logs": [{"exercise_id": ids["Squat"], "sets": [{"weight": 100, "reps": 5}]}]}).json()["session_id"]

    history = client.get("/workouts/history", headers=auth).json()
    assert len(history) == 1 and history[0]["volume_kg"] == 500

    r = client.patch(f"/workouts/sessions/{sid}", headers=auth, json={
        "logs": [{"exercise_id": ids["Squat"], "sets": [{"weight": 110, "reps": 5}, {"weight": 110, "reps": 4}]}]})
    assert r.status_code == 200 and r.json()["volume_kg"] == 990 and r.json()["name"] == "Leg day"

    other = register(client, "other@example.com")
    assert client.get(f"/workouts/sessions/{sid}", headers=other).status_code == 404
    assert client.delete(f"/workouts/sessions/{sid}", headers=other).status_code == 404
    assert client.get("/workouts/history", headers=other).json() == []

    assert client.delete(f"/workouts/sessions/{sid}", headers=auth).status_code == 204
    assert client.get("/workouts/history", headers=auth).json() == []


def test_exercise_records(client, auth):
    ids = exercise_ids(client, auth)
    d1 = (date.today() - timedelta(days=3)).isoformat()
    client.post("/workouts/log", headers=auth, json={"date": d1, "logs": [
        {"exercise_id": ids["Bench Press"], "sets": [{"weight": 80, "reps": 10}]}]})
    client.post("/workouts/log", headers=auth, json={"logs": [
        {"exercise_id": ids["Bench Press"], "sets": [{"weight": 90, "reps": 3}]}]})

    r = client.get(f"/workouts/exercises/{ids['Bench Press']}/history", headers=auth).json()
    assert r["records"]["heaviest_set"]["weight"] == 90
    # 80x10 (e1RM 106.7) beats 90x3 (e1RM 99.0)
    assert r["records"]["best_estimated_1rm"]["e1rm"] == 106.7
    assert [s["date"] for s in r["sessions"]] == [date.today().isoformat(), d1]

    other = register(client, "other@example.com")
    assert client.get(f"/workouts/exercises/{ids['Bench Press']}/history", headers=other).json()["sessions"] == []


def test_today_uses_client_date(client, auth):
    ids = exercise_ids(client, auth)
    client.post("/workouts/plan", headers=auth, json={"template_id": 1})
    local = (date.today() + timedelta(days=1)).isoformat()
    client.post("/workouts/log", headers=auth, json={
        "template_session_index": 0, "date": local, "logs": [{"exercise_id": ids["Squat"], "sets": [{"reps": 5, "weight": 60}]}]})
    assert client.get(f"/workouts/today?date={local}", headers=auth).json()["completed_today"] is True
