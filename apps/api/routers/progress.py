"""Progress summaries for the Overview and Progress pages. Read-only."""
from collections import defaultdict
from datetime import date as date_type, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

import dates
import models
import targets as targets_mod
from database import get_db
from dependencies import get_current_user, get_or_create_profile
from routers import nutrition, workouts

router = APIRouter(prefix="/progress", tags=["progress"])


def _food_by_day(db: Session, user: models.User, start: date_type, end: date_type) -> dict:
    """Calories and macros eaten per day, for days with at least one entry."""
    rows = (
        db.query(models.FoodLog)
        .filter(models.FoodLog.user_id == user.id, models.FoodLog.date >= start, models.FoodLog.date <= end)
        .all()
    )
    days: dict = defaultdict(lambda: {"calories": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0})
    for log in rows:
        item = log.food_item
        ratio = (log.quantity_g or 0) / 100.0
        d = days[log.date]
        d["calories"] += (item.calories_per_100g or 0) * ratio
        d["protein"] += (item.protein_per_100g or 0) * ratio
        d["carbs"] += (item.carbs_per_100g or 0) * ratio
        d["fat"] += (item.fat_per_100g or 0) * ratio
    return {k: {m: round(v, 1) for m, v in d.items()} for k, d in days.items()}


def _logging_streak(db: Session, user: models.User, today: date_type) -> int:
    """Consecutive days with food logged, ending today (or yesterday, if today isn't logged yet)."""
    logged = {
        r[0] for r in db.query(models.FoodLog.date)
        .filter(models.FoodLog.user_id == user.id, models.FoodLog.date >= today - timedelta(days=400))
        .distinct().all()
    }
    day = today if today in logged else today - timedelta(days=1)
    streak = 0
    while day in logged:
        streak += 1
        day -= timedelta(days=1)
    return streak


def _week_stats(food: dict, sessions: list, start: date_type, end: date_type) -> dict:
    in_range = [s for s in sessions if start <= s["date"] <= end]
    food_days = [v for k, v in food.items() if start <= k <= end]
    return {
        "workouts": len(in_range),
        "volume_kg": round(sum(s["volume_kg"] for s in in_range), 1),
        "sets": sum(s["total_sets"] for s in in_range),
        "days_logged": len(food_days),
        "avg_calories": round(sum(d["calories"] for d in food_days) / len(food_days)) if food_days else None,
        "avg_protein": round(sum(d["protein"] for d in food_days) / len(food_days)) if food_days else None,
    }


def _moving_average(points: list, window_days: int = 7) -> list:
    """Average of the weigh-ins in the trailing window, for each weigh-in. Smooths daily water swings."""
    out = []
    for p in points:
        window = [q["weight_kg"] for q in points if p["date"] - timedelta(days=window_days - 1) <= q["date"] <= p["date"]]
        out.append(round(sum(window) / len(window), 2))
    return out


def _lift_records(db: Session, user: models.User, start: date_type) -> list:
    """Best estimated 1RM per exercise, overall and in the period, for the user's most-logged lifts."""
    session_ids = workouts._owned_sessions(db, user).with_entities(models.WorkoutSession.id).subquery()
    rows = (
        db.query(models.WorkoutLog, models.WorkoutSession.date)
        .join(models.WorkoutSession, models.WorkoutLog.session_id == models.WorkoutSession.id)
        .filter(models.WorkoutLog.session_id.in_(session_ids.select()))
        .order_by(models.WorkoutSession.date)
        .all()
    )
    lifts: dict = {}
    for log, day in rows:
        best = max((workouts._epley_1rm(s.get("weight") or 0, s.get("reps") or 0) for s in log.sets or []), default=0)
        if best <= 0:
            continue
        entry = lifts.setdefault(log.exercise_id, {
            "exercise_id": log.exercise_id,
            "name": log.exercise.name if log.exercise else "?",
            "sessions": 0, "best_e1rm": 0.0, "best_date": None, "history": [],
        })
        entry["sessions"] += 1
        if best > entry["best_e1rm"]:
            entry["best_e1rm"], entry["best_date"] = round(best, 1), day
        if day >= start:
            entry["history"].append({"date": day, "e1rm": round(best, 1)})
    ranked = sorted(lifts.values(), key=lambda e: (-e["sessions"], e["name"]))[:6]
    for e in ranked:
        h = e["history"]
        e["change_e1rm"] = round(h[-1]["e1rm"] - h[0]["e1rm"], 1) if len(h) > 1 else None
    return ranked


@router.get("/summary")
def summary(
    today: Optional[date_type] = None,
    days: int = Query(30, ge=7, le=365),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Everything the Overview and Progress pages show.

    `today` is the user's local date. `days` is the range for the charts.
    """
    today = today or date_type.today()
    if dates.is_future(today):
        raise HTTPException(status_code=400, detail="Invalid date")
    start = today - timedelta(days=days - 1)
    week_start = today - timedelta(days=6)
    prev_week_start = today - timedelta(days=13)

    profile = get_or_create_profile(user, db)
    target_info = targets_mod.compute_targets(profile)
    food = _food_by_day(db, user, min(start, prev_week_start), today)
    sessions = [
        workouts._session_out(s)
        for s in workouts._owned_sessions(db, user)
        .filter(models.WorkoutSession.date >= min(start, prev_week_start), models.WorkoutSession.date <= today)
        .order_by(models.WorkoutSession.date)
        .all()
    ]

    weights = (
        db.query(models.BodyMetric)
        .filter(models.BodyMetric.user_id == user.id, models.BodyMetric.date >= start,
                models.BodyMetric.date <= today, models.BodyMetric.weight_kg.isnot(None))
        .order_by(models.BodyMetric.date).all()
    )
    points = [{"id": w.id, "date": w.date, "weight_kg": w.weight_kg} for w in weights]
    for p, avg in zip(points, _moving_average(points)):
        p["trend_kg"] = avg
    latest_weight = (
        db.query(models.BodyMetric)
        .filter(models.BodyMetric.user_id == user.id, models.BodyMetric.weight_kg.isnot(None))
        .order_by(models.BodyMetric.date.desc()).first()
    )

    daily = []
    for i in range(days):
        d = start + timedelta(days=i)
        f = food.get(d)
        daily.append({"date": d, **(f or {"calories": None, "protein": None, "carbs": None, "fat": None})})

    weekly_workouts = defaultdict(lambda: {"workouts": 0, "volume_kg": 0.0})
    for s in sessions:
        if s["date"] >= start:
            monday = s["date"] - timedelta(days=s["date"].weekday())
            weekly_workouts[monday]["workouts"] += 1
            weekly_workouts[monday]["volume_kg"] = round(weekly_workouts[monday]["volume_kg"] + s["volume_kg"], 1)

    return {
        "today": today,
        "days": days,
        "profile_complete": target_info["complete"],
        "goal": profile.goal.value if profile.goal else None,
        "targets": target_info["targets"],
        "food_today": nutrition.get_day(date=today, db=db, user=user),
        "planned_workout": workouts.get_today_workout(date=today, db=db, user=user),
        "this_week": _week_stats(food, sessions, week_start, today),
        "last_week": _week_stats(food, sessions, prev_week_start, week_start - timedelta(days=1)),
        "logging_streak": _logging_streak(db, user, today),
        "weight": {
            "latest": {"date": latest_weight.date, "weight_kg": latest_weight.weight_kg} if latest_weight else None,
            "points": points,
            "change_kg": round(points[-1]["trend_kg"] - points[0]["trend_kg"], 1) if len(points) > 1 else None,
        },
        "daily_food": daily,
        "weekly_workouts": [{"week_start": k, **v} for k, v in sorted(weekly_workouts.items())],
        "recent_workouts": [
            {"id": s["id"], "date": s["date"], "name": s["name"], "volume_kg": s["volume_kg"], "total_sets": s["total_sets"]}
            for s in reversed(sessions[-5:])
        ],
        "lifts": _lift_records(db, user, start),
    }
