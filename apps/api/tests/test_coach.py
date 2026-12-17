"""Coach tests with a scripted stand-in for the Claude API (no network, no cost)."""
from datetime import date

import pytest
from anthropic.types.beta import BetaMessage

from agents import coach


def _msg(content, stop_reason):
    return BetaMessage.model_validate({
        "id": "msg_test", "type": "message", "role": "assistant", "model": coach.MODEL,
        "content": content, "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    })


def tool_call(name, args, call_id="toolu_1"):
    return _msg([{"type": "tool_use", "id": call_id, "name": name, "input": args}], "tool_use")


def text(t):
    return _msg([{"type": "text", "text": t}], "end_turn")


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.beta = self
        self.messages = self

    def create(self, **kwargs):
        self.requests.append(kwargs)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


@pytest.fixture
def fake(monkeypatch):
    def install(*script):
        client = FakeClient(script)
        monkeypatch.setattr(coach, "_get_client", lambda: client)
        return client
    return install


def test_coach_logs_food_and_remembers(client, auth, fake):
    egg = client.get("/nutrition/search?q=egg", headers=auth).json()[0]["id"]
    api = fake(
        tool_call("log_food", {"food_item_id": egg, "servings": 2, "meal_type": "Breakfast"}),
        tool_call("save_memory", {"note": "Vegetarian, eats eggs"}, "toolu_2"),
        text("Logged 2 eggs for breakfast: 155 kcal."),
    )
    today = date.today().isoformat()
    r = client.post("/coach/chat", headers=auth, json={"message": "had 2 eggs, I'm vegetarian btw", "today": today})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reply"].startswith("Logged 2 eggs")
    assert [a["type"] for a in body["actions"]] == ["food", "memory"]

    # The diary really changed, through the same code path as the app.
    assert client.get("/nutrition/day", headers=auth).json()["totals"]["calories"] == 155
    assert [m["note"] for m in client.get("/coach/memories", headers=auth).json()] == ["Vegetarian, eats eggs"]

    # Request shape: user message, then the app's context note, then the tool loop.
    first = api.requests[0]
    assert first["model"] == coach.MODEL and first["tools"] == coach.TOOLS
    roles = [m["role"] for m in first["messages"]]
    assert roles == ["user", "system"]
    assert today in first["messages"][1]["content"]
    last = api.requests[-1]["messages"]
    assert [m["role"] for m in last] == ["user", "system", "assistant", "user", "assistant", "user"]
    assert last[3]["content"][0]["type"] == "tool_result"

    # The next turn replays the stored history unchanged and sees the saved note.
    api2 = fake(text("You've had 155 kcal so far."))
    client.post("/coach/chat", headers=auth, json={"message": "how am I doing?", "today": today})
    replay = api2.requests[0]["messages"]
    assert replay[:7] == last + [{"role": "assistant", "content": [{"type": "text", "text": "Logged 2 eggs for breakfast: 155 kcal."}]}]
    assert "Vegetarian, eats eggs" in replay[-1]["content"]

    convo = client.get("/coach/conversation", headers=auth).json()["messages"]
    assert [(m["role"], m["text"]) for m in convo] == [
        ("user", "had 2 eggs, I'm vegetarian btw"),
        ("assistant", "Logged 2 eggs for breakfast: 155 kcal."),
        ("user", "how am I doing?"),
        ("assistant", "You've had 155 kcal so far."),
    ]
    assert len(convo[1]["actions"]) == 2


def test_tool_errors_go_back_to_the_model(client, auth, fake):
    api = fake(
        tool_call("log_food", {"food_item_id": 99999, "meal_type": "Lunch"}),
        tool_call("delete_food_entry", {"entry_id": 12345}, "toolu_2"),
        text("I couldn't find that food."),
    )
    r = client.post("/coach/chat", headers=auth, json={"message": "log something"})
    assert r.status_code == 200 and r.json()["actions"] == []
    results = [m for m in api.requests[-1]["messages"] if m["role"] == "user"][1:]
    assert results[0]["content"][0]["is_error"] and "not found" in results[0]["content"][0]["content"]
    assert results[1]["content"][0]["is_error"]


def test_coach_cannot_touch_other_users_data(client, auth, fake):
    from conftest import register
    egg = client.get("/nutrition/search?q=egg", headers=auth).json()[0]["id"]
    entry = client.post("/nutrition/log", headers=auth, json={"food_item_id": egg}).json()
    other = register(client, "other@example.com")
    fake(tool_call("delete_food_entry", {"entry_id": entry["id"]}), text("ok"))
    client.post("/coach/chat", headers=other, json={"message": "delete it"})
    assert client.get("/nutrition/day", headers=auth).json()["totals"]["calories"] == 77.5


def test_workout_and_profile_tools(client, auth, fake):
    squat = client.get("/workouts/exercises?q=squat", headers=auth).json()[0]["id"]
    fake(
        tool_call("update_profile", {"age": 30, "height_cm": 180, "weight_kg": 80, "sex": "male", "goal": "fat_loss"}),
        tool_call("log_workout", {"name": "Legs", "exercises": [
            {"exercise_id": squat, "sets": [{"reps": 5, "weight_kg": 100}, {"reps": 5, "weight_kg": 100}]}
        ]}, "toolu_2"),
        tool_call("log_body_weight", {"weight_kg": 79.5}, "toolu_3"),
        text("Done."),
    )
    r = client.post("/coach/chat", headers=auth, json={"message": "..."})
    assert [a["type"] for a in r.json()["actions"]] == ["profile", "workout", "weight"]
    assert client.get("/workouts/history", headers=auth).json()[0]["volume_kg"] == 1000
    prof = client.get("/profile", headers=auth).json()
    assert prof["weight_kg"] == 79.5 and prof["goal"] == "fat_loss" and prof["onboarding_complete"]


def test_api_failure_keeps_history_valid(client, auth, fake):
    import anthropic
    import httpx2
    err = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    fake(err)
    r = client.post("/coach/chat", headers=auth, json={"message": "hi"})
    assert r.status_code == 503
    api = fake(text("Hi!"))
    assert client.post("/coach/chat", headers=auth, json={"message": "hi again"}).status_code == 200
    roles = [m["role"] for m in api.requests[0]["messages"]]
    # Every system note is followed by an assistant turn (or is last).
    assert roles == ["user", "system", "assistant", "user", "system"]


def test_new_conversation_and_validation(client, auth, fake):
    fake(text("Hi!"))
    client.post("/coach/chat", headers=auth, json={"message": "hi"})
    assert len(client.get("/coach/conversation", headers=auth).json()["messages"]) == 2
    client.post("/coach/conversation/new", headers=auth)
    assert client.get("/coach/conversation", headers=auth).json()["messages"] == []
    assert client.post("/coach/chat", headers=auth, json={"message": "  "}).status_code == 400
    bad = {"message": "x", "image": {"media_type": "image/jpeg", "data": "not base64!!"}}
    assert client.post("/coach/chat", headers=auth, json=bad).status_code == 400


def test_not_configured(client, auth, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(coach, "_client", None)
    r = client.post("/coach/chat", headers=auth, json={"message": "hi"})
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["detail"]
