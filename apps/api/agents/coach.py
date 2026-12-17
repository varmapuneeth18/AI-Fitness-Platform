"""The AI coach: a Claude tool-calling loop over the user's own diary, workouts and profile.

Every tool runs the same code as the matching REST endpoint (the router functions are
called directly), so the coach can do exactly what the user can do in the app, with the
same validation and the same ownership checks, and nothing more.

Conversation history is stored in `coach_messages` and replayed to the API verbatim.
Rows are only appended, never edited: the model's earlier turns, including thinking
blocks, have to come back unchanged.
"""
import json
import logging
import os
from datetime import date as date_type, timedelta
from typing import Any, Callable, Dict, List, Optional

import anthropic
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

import models
import targets as targets_mod
from dependencies import get_or_create_profile
from routers import nutrition, profile as profile_router, workouts

log = logging.getLogger(__name__)

MODEL = os.getenv("COACH_MODEL", "claude-opus-5-5")
EFFORT = os.getenv("COACH_EFFORT", "medium")
MAX_TOOL_ROUNDS = 8
# Start a fresh thread once a conversation gets this long (rows, including tool calls).
MAX_THREAD_ROWS = 160

SYSTEM_PROMPT = """You are Forge Coach, the personal fitness and nutrition coach inside the Forge app. \
The person you're talking to tracks their food, workouts and body weight in this app, and you can read \
and change that data with your tools.

How to coach:
- Every person is different. Base advice on this person's profile, goal, targets, logs and the notes \
you've saved about them, not on generic rules. If something important is missing (age, weight, goal, \
an injury, what equipment they have), ask for it, and save lasting facts with save_memory.
- Be practical and specific: numbers, foods, sets and reps they can act on today.
- Keep replies short and easy to read on a phone. Use a short list when it helps; skip long preambles.
- You are not a doctor or dietitian. For pain, injuries, eating disorders, pregnancy, medical conditions \
or medication, give general guidance only and suggest a professional. Never recommend eating below the \
calorie floor in their targets, extreme cuts, or unsafe training loads.

Logging:
- When they tell you what they ate or did, log it. Don't ask for confirmation first unless something \
important is genuinely ambiguous (an amount that could be 10x off, which day).
- For food, search the database first and log by grams or servings. If nothing fits (restaurant meals, \
home cooking, a photo), estimate and use quick_add_food, and say it's an estimate.
- For a photo of food: name what you see, estimate portions and totals, log it, and say how confident \
you are so they can correct you.
- For workouts, look up exercise ids with find_exercises before log_workout. Weights are in kg; convert \
pounds (1 lb = 0.4536 kg).
- After logging, confirm briefly what you logged with the key numbers, and what's left for the day if useful.
- Only delete or change existing entries when they ask you to.
- Dates: use the user's local date from the context note. "Yesterday" means the day before it. \
Never log anything in the future.

Memory:
- Use save_memory for lasting facts that should shape future advice: injuries and limitations, food \
preferences, allergies and diets, schedule, equipment, experience level, what motivates them. Don't save \
one-off details. Tell them briefly when you save something. Use forget_memory when a note is out of date.

Each user message is followed by a context note from the app (not written by the user) with the date, \
their profile, targets, today's totals and your saved notes. Trust it over older messages."""


# ---- Tool definitions ----------------------------------------------------------------

def _obj(properties: dict, required: List[str]) -> dict:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


DATE = {"type": "string", "description": "YYYY-MM-DD. Defaults to the user's today."}
MEAL = {"type": "string", "enum": ["Breakfast", "Lunch", "Dinner", "Snack"]}

TOOLS: List[dict] = [
    {
        "name": "get_food_diary",
        "description": "Get one day's food diary: every entry (with entry ids) by meal, totals, targets and what's left.",
        "input_schema": _obj({"date": DATE}, []),
    },
    {
        "name": "search_foods",
        "description": "Search the food database (and the user's own saved foods). Returns ids, serving sizes and nutrition per 100 g.",
        "input_schema": _obj({"query": {"type": "string", "description": "Food name, e.g. 'greek yogurt'"}}, ["query"]),
    },
    {
        "name": "log_food",
        "description": "Log a food from the database. Give grams or servings (of the food's serving size); with neither, one serving (or 100 g) is logged.",
        "input_schema": _obj({
            "food_item_id": {"type": "integer"},
            "meal_type": MEAL,
            "quantity_g": {"type": "number"},
            "servings": {"type": "number"},
            "date": DATE,
        }, ["food_item_id", "meal_type"]),
    },
    {
        "name": "quick_add_food",
        "description": "Log a food by its totals when it isn't in the database: restaurant meals, home cooking, photo estimates. Saved to the user's own foods.",
        "input_schema": _obj({
            "name": {"type": "string"},
            "calories": {"type": "number"},
            "protein_g": {"type": "number"},
            "carbs_g": {"type": "number"},
            "fat_g": {"type": "number"},
            "fiber_g": {"type": "number"},
            "grams": {"type": "number", "description": "Portion weight, if known."},
            "meal_type": MEAL,
            "date": DATE,
        }, ["name", "calories", "protein_g", "carbs_g", "fat_g", "meal_type"]),
    },
    {
        "name": "update_food_entry",
        "description": "Change the amount, meal or date of a diary entry (ids come from get_food_diary).",
        "input_schema": _obj({
            "entry_id": {"type": "integer"},
            "quantity_g": {"type": "number"},
            "meal_type": MEAL,
            "date": DATE,
        }, ["entry_id"]),
    },
    {
        "name": "delete_food_entry",
        "description": "Delete a diary entry. Only when the user asks.",
        "input_schema": _obj({"entry_id": {"type": "integer"}}, ["entry_id"]),
    },
    {
        "name": "copy_meals",
        "description": "Copy diary entries from one day to another, optionally just one meal (e.g. 'same breakfast as yesterday').",
        "input_schema": _obj({"from_date": DATE, "to_date": DATE, "meal_type": MEAL}, ["from_date"]),
    },
    {
        "name": "get_workout_history",
        "description": "Recent workout sessions with exercises, sets, and volume, newest first.",
        "input_schema": _obj({"limit": {"type": "integer", "description": "1-30, default 10"}}, []),
    },
    {
        "name": "get_planned_workout",
        "description": "The next session of the user's active workout plan, with last time's sets for each exercise.",
        "input_schema": _obj({"date": DATE}, []),
    },
    {
        "name": "find_exercises",
        "description": "Find exercises by name and/or muscle group, to get ids for log_workout.",
        "input_schema": _obj({
            "query": {"type": "string"},
            "muscle_group": {"type": "string"},
        }, []),
    },
    {
        "name": "get_exercise_progress",
        "description": "One exercise's history and personal records (heaviest set, best estimated 1RM).",
        "input_schema": _obj({"exercise_id": {"type": "integer"}}, ["exercise_id"]),
    },
    {
        "name": "log_workout",
        "description": "Log a completed workout session. Weights in kg (0 for bodyweight).",
        "input_schema": _obj({
            "name": {"type": "string", "description": "e.g. 'Push day'"},
            "date": DATE,
            "notes": {"type": "string"},
            "exercises": {
                "type": "array",
                "items": _obj({
                    "exercise_id": {"type": "integer"},
                    "sets": {
                        "type": "array",
                        "items": _obj({
                            "reps": {"type": "integer"},
                            "weight_kg": {"type": "number"},
                            "rpe": {"type": "number"},
                        }, ["reps", "weight_kg"]),
                    },
                }, ["exercise_id", "sets"]),
            },
        }, ["exercises"]),
    },
    {
        "name": "get_profile",
        "description": "The user's profile (age, height, weight, sex, activity, goal, diet, equipment) and their computed daily targets.",
        "input_schema": _obj({}, []),
    },
    {
        "name": "update_profile",
        "description": "Update profile fields the user gives you. Targets are recalculated from them. custom_calories etc. override the computed targets; only set those when the user asks for a specific number.",
        "input_schema": _obj({
            "age": {"type": "integer"},
            "height_cm": {"type": "number"},
            "weight_kg": {"type": "number"},
            "sex": {"type": "string", "enum": ["male", "female", "other"]},
            "activity_level": {"type": "string", "enum": [a.value for a in models.ActivityLevel]},
            "goal": {"type": "string", "enum": [g.value for g in models.GoalType]},
            "dietary_restrictions": {"type": "array", "items": {"type": "string"}},
            "equipment": {"type": "array", "items": {"type": "string"}},
            "custom_calories": {"type": "number"},
            "custom_protein_g": {"type": "number"},
        }, []),
    },
    {
        "name": "log_body_weight",
        "description": "Record a weigh-in (kg). One per day; a second one the same day replaces the first.",
        "input_schema": _obj({"weight_kg": {"type": "number"}, "date": DATE}, ["weight_kg"]),
    },
    {
        "name": "get_weight_trend",
        "description": "Weigh-ins over the last N days with the change over the period.",
        "input_schema": _obj({"days": {"type": "integer", "description": "Default 30"}}, []),
    },
    {
        "name": "save_memory",
        "description": "Remember a lasting fact about the user for future conversations (injury, preference, schedule, diet...).",
        "input_schema": _obj({"note": {"type": "string"}}, ["note"]),
    },
    {
        "name": "forget_memory",
        "description": "Delete a saved note that's wrong or out of date (ids are in the context note).",
        "input_schema": _obj({"memory_id": {"type": "integer"}}, ["memory_id"]),
    },
]
# Strict schemas guarantee well-formed inputs for the tools that write data. The API caps
# optional parameters across strict tools at 24, so read-only tools and update_profile
# (whose input is validated by the same Pydantic model as PATCH /profile) are left loose.
NOT_STRICT = {"get_food_diary", "get_workout_history", "get_planned_workout", "find_exercises",
              "get_weight_trend", "update_profile"}
for _t in TOOLS:
    if _t["name"] not in NOT_STRICT:
        _t["strict"] = True


# ---- Tool implementations --------------------------------------------------------------

class ToolContext:
    def __init__(self, db: Session, user: models.User, today: date_type):
        self.db = db
        self.user = user
        self.today = today
        self.actions: List[dict] = []

    def day(self, value: Optional[str]) -> date_type:
        return date_type.fromisoformat(value) if value else self.today


def _food_line(e) -> dict:
    return {
        "entry_id": e.id, "food": e.food_item.name, "grams": round(e.quantity_g, 1), "meal": e.meal_type,
        "kcal": e.calories, "protein": e.protein, "carbs": e.carbs, "fat": e.fat,
    }


def _diary(ctx: ToolContext, args: dict):
    d = nutrition.get_day(date=ctx.day(args.get("date")), db=ctx.db, user=ctx.user)
    return {
        "date": d["date"],
        "entries": [_food_line(e) for meal in d["meals"].values() for e in meal],
        "totals": d["totals"], "targets": d["targets"], "remaining": d["remaining"],
    }


def _search(ctx: ToolContext, args: dict):
    foods = nutrition.search_food(q=args["query"][:100], limit=8, db=ctx.db, user=ctx.user)
    return [
        {
            "id": f.id, "name": f.name, "brand": f.brand, "own_food": f.is_custom,
            "serving": f"{f.serving_size_g:g} g ({f.serving_unit or 'serving'})" if f.serving_size_g else None,
            "per_100g": {"kcal": f.calories_per_100g, "protein": f.protein_per_100g,
                         "carbs": f.carbs_per_100g, "fat": f.fat_per_100g},
        }
        for f in foods
    ]


def _logged(ctx: ToolContext, e, verb="Logged"):
    # Quick-add estimates are stored as a notional 100 g "portion"; don't show that as a weight.
    portion = e.food_item.serving_unit == "portion" and e.food_item.serving_size_g
    amount = f"{e.quantity_g / e.food_item.serving_size_g:g} portion" if portion else f"{e.quantity_g:g} g"
    ctx.actions.append({
        "type": "food",
        "summary": f"{verb} {e.food_item.name} ({amount}) to {e.meal_type}: {e.calories:g} kcal, {e.protein:g} g protein",
    })
    return _food_line(e)


def _log_food(ctx: ToolContext, args: dict):
    body = nutrition.FoodLogCreate(
        food_item_id=args["food_item_id"], meal_type=args["meal_type"], quantity_g=args.get("quantity_g"),
        servings=args.get("servings"), date=ctx.day(args.get("date")),
    )
    return _logged(ctx, nutrition.log_food(body, db=ctx.db, user=ctx.user))


def _quick_add(ctx: ToolContext, args: dict):
    body = nutrition.QuickAdd(**{**args, "date": ctx.day(args.get("date"))})
    return _logged(ctx, nutrition.quick_add(body, db=ctx.db, user=ctx.user))


def _update_entry(ctx: ToolContext, args: dict):
    changes = {k: v for k, v in args.items() if k != "entry_id" and v is not None}
    if "date" in changes:
        changes["date"] = ctx.day(changes["date"])
    body = nutrition.FoodLogUpdate(**changes)
    return _logged(ctx, nutrition.update_log(args["entry_id"], body, db=ctx.db, user=ctx.user), verb="Updated")


def _delete_entry(ctx: ToolContext, args: dict):
    entry = nutrition._get_log(ctx.db, ctx.user, args["entry_id"])
    name = entry.food_item.name
    nutrition.delete_log(args["entry_id"], db=ctx.db, user=ctx.user)
    ctx.actions.append({"type": "food", "summary": f"Deleted {name} from the diary"})
    return {"deleted": args["entry_id"]}


def _copy(ctx: ToolContext, args: dict):
    body = nutrition.CopyMeals(from_date=ctx.day(args["from_date"]), to_date=ctx.day(args.get("to_date")),
                               meal_type=args.get("meal_type"))
    copies = nutrition.copy_meals(body, db=ctx.db, user=ctx.user)
    kcal = round(sum(c.calories for c in copies))
    ctx.actions.append({"type": "food", "summary": f"Copied {len(copies)} item(s) from {body.from_date} ({kcal} kcal)"})
    return [_food_line(c) for c in copies]


def _history(ctx: ToolContext, args: dict):
    limit = max(1, min(int(args.get("limit") or 10), 30))
    return workouts.workout_history(limit=limit, before=None, db=ctx.db, user=ctx.user)


def _planned(ctx: ToolContext, args: dict):
    return workouts.get_today_workout(date=ctx.day(args.get("date")), db=ctx.db, user=ctx.user) or {
        "plan": None, "note": "No active plan. They can pick one on the Workouts page."
    }


def _find_exercises(ctx: ToolContext, args: dict):
    found = workouts.list_exercises(q=args.get("query"), muscle_group=args.get("muscle_group"), db=ctx.db, user=ctx.user)
    return [{"id": e.id, "name": e.name, "muscle_group": e.muscle_group, "category": e.category} for e in found[:25]]


def _progress(ctx: ToolContext, args: dict):
    out = workouts.exercise_history(args["exercise_id"], limit=10, db=ctx.db, user=ctx.user)
    out["exercise"] = out["exercise"].model_dump()
    return out


def _log_workout(ctx: ToolContext, args: dict):
    body = workouts.SessionLogCreate(
        name=args.get("name"), date=ctx.day(args.get("date")), notes=args.get("notes"),
        logs=[
            workouts.ExerciseLog(
                exercise_id=ex["exercise_id"],
                sets=[workouts.SetLog(reps=s["reps"], weight=s.get("weight_kg") or 0, rpe=s.get("rpe")) for s in ex["sets"]],
            )
            for ex in args["exercises"]
        ],
    )
    result = workouts.log_workout(body, db=ctx.db, user=ctx.user)
    s = result["session"]
    ctx.actions.append({
        "type": "workout",
        "summary": f"Logged workout '{s['name']}': {len(s['exercises'])} exercises, {s['total_sets']} sets, {s['volume_kg']:g} kg volume",
    })
    return s


def _get_profile(ctx: ToolContext, args: dict):
    p = profile_router.get_profile(db=ctx.db, user=ctx.user).model_dump(exclude={"email"})
    return {"profile": p, "targets": targets_mod.compute_targets(get_or_create_profile(ctx.user, ctx.db))}


def _update_profile(ctx: ToolContext, args: dict):
    changes = {k: v for k, v in args.items() if v is not None and not k.startswith("custom_")}
    custom = {k[len("custom_"):]: v for k, v in args.items() if k.startswith("custom_") and v is not None}
    if custom:
        existing = get_or_create_profile(ctx.user, ctx.db).custom_targets or {}
        changes["custom_targets"] = {**existing, **custom}
    if not changes:
        return {"error": "Nothing to update"}
    body = profile_router.ProfileUpdate(**changes, today=ctx.today)
    out = profile_router.update_profile(body, db=ctx.db, user=ctx.user)
    ctx.actions.append({"type": "profile", "summary": "Updated profile: " + ", ".join(sorted(changes))})
    return {"profile": out.model_dump(exclude={"email"}),
            "targets": targets_mod.compute_targets(get_or_create_profile(ctx.user, ctx.db))["targets"]}


def _log_weight(ctx: ToolContext, args: dict):
    body = profile_router.WeightIn(weight_kg=args["weight_kg"], date=ctx.day(args.get("date")))
    entry = profile_router.log_weight(body, db=ctx.db, user=ctx.user)
    ctx.actions.append({"type": "weight", "summary": f"Logged weight {entry.weight_kg:g} kg on {entry.date}"})
    return {"date": entry.date, "weight_kg": entry.weight_kg}


def _weight_trend(ctx: ToolContext, args: dict):
    days = max(7, min(int(args.get("days") or 30), 365))
    rows = profile_router.list_weights(start=ctx.today - timedelta(days=days), end=ctx.today, db=ctx.db, user=ctx.user)
    points = [{"date": r.date, "kg": r.weight_kg} for r in rows]
    change = round(points[-1]["kg"] - points[0]["kg"], 1) if len(points) > 1 else None
    return {"days": days, "weigh_ins": points, "change_kg": change}


def _save_memory(ctx: ToolContext, args: dict):
    note = args["note"].strip()[:500]
    if not note:
        return {"error": "Empty note"}
    count = ctx.db.query(models.CoachMemory).filter(models.CoachMemory.user_id == ctx.user.id).count()
    if count >= 50:
        return {"error": "Too many saved notes; forget an outdated one first"}
    m = models.CoachMemory(user_id=ctx.user.id, note=note)
    ctx.db.add(m)
    ctx.db.commit()
    ctx.actions.append({"type": "memory", "summary": f"Remembered: {note}"})
    return {"saved": m.id}


def _forget_memory(ctx: ToolContext, args: dict):
    m = ctx.db.query(models.CoachMemory).filter(
        models.CoachMemory.id == args["memory_id"], models.CoachMemory.user_id == ctx.user.id
    ).first()
    if m is None:
        return {"error": "No such note"}
    ctx.db.delete(m)
    ctx.db.commit()
    ctx.actions.append({"type": "memory", "summary": f"Forgot: {m.note}"})
    return {"deleted": args["memory_id"]}


HANDLERS: Dict[str, Callable[[ToolContext, dict], Any]] = {
    "get_food_diary": _diary,
    "search_foods": _search,
    "log_food": _log_food,
    "quick_add_food": _quick_add,
    "update_food_entry": _update_entry,
    "delete_food_entry": _delete_entry,
    "copy_meals": _copy,
    "get_workout_history": _history,
    "get_planned_workout": _planned,
    "find_exercises": _find_exercises,
    "get_exercise_progress": _progress,
    "log_workout": _log_workout,
    "get_profile": _get_profile,
    "update_profile": _update_profile,
    "log_body_weight": _log_weight,
    "get_weight_trend": _weight_trend,
    "save_memory": _save_memory,
    "forget_memory": _forget_memory,
}
assert set(HANDLERS) == {t["name"] for t in TOOLS}


def run_tool(ctx: ToolContext, name: str, args: dict) -> dict:
    """Run one tool and return a tool_result payload. Errors go back to the model, not the user."""
    handler = HANDLERS.get(name)
    if handler is None:
        return {"content": f"Unknown tool {name}", "is_error": True}
    try:
        result = handler(ctx, args or {})
        return {"content": json.dumps(result, default=str)}
    except HTTPException as e:
        ctx.db.rollback()
        return {"content": f"Error: {e.detail}", "is_error": True}
    except (ValidationError, ValueError, KeyError, TypeError) as e:
        ctx.db.rollback()
        return {"content": f"Invalid input: {e}", "is_error": True}
    except Exception:
        ctx.db.rollback()
        log.exception("coach: tool %s failed", name)
        return {"content": "Error: the tool failed unexpectedly", "is_error": True}


# ---- Conversation --------------------------------------------------------------------------

def context_note(db: Session, user: models.User, today: date_type) -> str:
    """Per-turn facts for the model. Sent as a system message after the user's message."""
    prof = get_or_create_profile(user, db)
    t = targets_mod.compute_targets(prof)
    day = nutrition.get_day(date=today, db=db, user=user)
    memories = (
        db.query(models.CoachMemory).filter(models.CoachMemory.user_id == user.id).order_by(models.CoachMemory.id).all()
    )
    last_workout = workouts.workout_history(limit=1, before=None, db=db, user=user)
    facts = {
        "today": f"{today.isoformat()} ({today.strftime('%A')})",
        "profile": {
            "name": prof.full_name, "age": prof.age, "sex": prof.sex, "height_cm": prof.height_cm,
            "weight_kg": prof.weight_kg,
            "goal": prof.goal.value if prof.goal else None,
            "activity_level": prof.activity_level.value if prof.activity_level else None,
            "dietary_restrictions": prof.dietary_restrictions or [], "equipment": prof.equipment or [],
            "missing_for_targets": t["missing_fields"],
        },
        "daily_targets": t["targets"] if t["complete"] else "not set: profile incomplete",
        "eaten_today": day["totals"],
        "left_today": day["remaining"],
        "last_workout": (
            {"date": last_workout[0]["date"], "name": last_workout[0]["name"]} if last_workout else None
        ),
        "saved_notes": [{"id": m.id, "note": m.note} for m in memories],
    }
    return "Context from the app (not from the user):\n" + json.dumps(facts, default=str)


def current_thread(db: Session, user: models.User) -> models.CoachThread:
    thread = (
        db.query(models.CoachThread).filter(models.CoachThread.user_id == user.id)
        .order_by(models.CoachThread.id.desc()).first()
    )
    if thread is None:
        thread = new_thread(db, user)
    return thread


def new_thread(db: Session, user: models.User) -> models.CoachThread:
    thread = models.CoachThread(user_id=user.id)
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return thread


def _history_rows(db: Session, thread: models.CoachThread) -> List[models.CoachMessage]:
    return (
        db.query(models.CoachMessage).filter(models.CoachMessage.thread_id == thread.id)
        .order_by(models.CoachMessage.id).all()
    )


def _add(db: Session, thread: models.CoachThread, role: str, content, **extra) -> models.CoachMessage:
    row = models.CoachMessage(thread_id=thread.id, role=role, content=content, **extra)
    db.add(row)
    db.commit()
    return row


class CoachUnavailable(Exception):
    pass


_client: Optional[anthropic.Anthropic] = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise CoachUnavailable("The coach isn't configured yet (ANTHROPIC_API_KEY is not set).")
        _client = anthropic.Anthropic(timeout=120.0)
    return _client


def chat(
    db: Session,
    user: models.User,
    text: str,
    today: date_type,
    image: Optional[dict] = None,
) -> dict:
    """Run one user turn to completion. Returns the reply and what the coach did.

    `image` is {"media_type": "image/jpeg", "data": "<base64>"} for a photo (e.g. a meal).
    """
    client = _get_client()
    thread = current_thread(db, user)
    if len(_history_rows(db, thread)) >= MAX_THREAD_ROWS:
        thread = new_thread(db, user)

    user_content: List[dict] = []
    if image:
        user_content.append({"type": "image", "source": {"type": "base64", **image}})
    user_content.append({"type": "text", "text": text or "(photo)"})
    _add(db, thread, "user", user_content, display_text=text or "", has_image=bool(image))
    _add(db, thread, "system", context_note(db, user, today))

    ctx = ToolContext(db, user, today)
    reply = None
    for _ in range(MAX_TOOL_ROUNDS):
        messages = [{"role": r.role, "content": r.content} for r in _history_rows(db, thread)]
        try:
            response = client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
                output_config={"effort": EFFORT},
                cache_control={"type": "ephemeral"},
                # If a safety classifier declines, retry on the model the API picks for that case.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APIError as e:
            # Close the turn so the stored history stays valid (a system note can't be followed by
            # another user message), then tell the user.
            if isinstance(e, anthropic.RateLimitError):
                msg = "The coach is busy right now. Try again in a minute."
            elif isinstance(e, anthropic.APIConnectionError):
                msg = "Couldn't reach the coach. Try again in a moment."
            else:
                msg = "The coach hit an error. Try again in a moment."
            log.error("coach: %s: %s", type(e).__name__, getattr(e, "message", e))
            _add(db, thread, "assistant", [{"type": "text", "text": "(No reply: the request failed.)"}],
                 display_text=msg, actions=ctx.actions or None)
            raise CoachUnavailable(msg)

        content = [b.to_dict() for b in response.content]
        text_out = "\n\n".join(b.text for b in response.content if b.type == "text").strip()

        if response.stop_reason == "refusal":
            reply = "I can't help with that one. I'm happy to help with your training, food or progress though."
            _add(db, thread, "assistant", content or [{"type": "text", "text": reply}], display_text=reply,
                 actions=ctx.actions or None)
            return {"reply": reply, "actions": ctx.actions, "thread_id": thread.id}

        if response.stop_reason == "tool_use":
            _add(db, thread, "assistant", content)
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    r = run_tool(ctx, block.name, block.input)
                    results.append({"type": "tool_result", "tool_use_id": block.id, **r})
            _add(db, thread, "user", results)
            continue

        # end_turn, max_tokens or anything else: this is the reply.
        reply = text_out or "Done."
        _add(db, thread, "assistant", content, display_text=reply, actions=ctx.actions or None)
        return {"reply": reply, "actions": ctx.actions, "thread_id": thread.id}

    # Out of tool rounds. Close the turn with a visible note so the history stays valid.
    reply = "That took more steps than I can do at once. Here's what I've done so far; ask me to continue."
    _add(db, thread, "assistant", [{"type": "text", "text": reply}], display_text=reply, actions=ctx.actions or None)
    return {"reply": reply, "actions": ctx.actions, "thread_id": thread.id}


def transcript(db: Session, user: models.User) -> dict:
    """The current thread as the chat UI shows it."""
    thread = current_thread(db, user)
    rows = [r for r in _history_rows(db, thread) if r.display_text is not None]
    return {
        "thread_id": thread.id,
        "messages": [
            {"id": r.id, "role": r.role, "text": r.display_text, "actions": r.actions or [],
             "has_image": bool(r.has_image), "created_at": r.created_at}
            for r in rows
        ],
    }
