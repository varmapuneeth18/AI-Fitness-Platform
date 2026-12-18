from datetime import date as date_type
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

import dates
import models
from database import get_db
from dependencies import get_current_user

router = APIRouter(
    prefix="/workouts",
    tags=["workouts"],
)


# ---- Schemas -----------------------------------------------------------------------

class WorkoutPlanCreate(BaseModel):
    template_id: int


class SetLog(BaseModel):
    weight: float = Field(0, ge=0, le=1000)  # kg; 0 for bodyweight
    reps: int = Field(..., ge=0, le=500)
    rpe: Optional[float] = Field(None, ge=1, le=10)


class ExerciseLog(BaseModel):
    exercise_id: int
    sets: List[SetLog]
    notes: Optional[str] = Field(None, max_length=500)


class SessionLogCreate(BaseModel):
    logs: List[ExerciseLog]
    name: Optional[str] = Field(None, max_length=120)
    date: Optional[date_type] = None
    notes: Optional[str] = Field(None, max_length=1000)
    # Which session of the active plan this was, as returned by GET /workouts/today.
    template_session_index: Optional[int] = Field(None, ge=0)
    # Accepted for older clients; ignored. A new session is always created.
    session_id: Optional[int] = None


class SessionUpdate(BaseModel):
    logs: Optional[List[ExerciseLog]] = None
    name: Optional[str] = Field(None, max_length=120)
    date: Optional[date_type] = None
    notes: Optional[str] = Field(None, max_length=1000)


class ExerciseOut(BaseModel):
    id: int
    name: str
    muscle_group: Optional[str] = None
    category: Optional[str] = None
    model_config = {"from_attributes": True}


# ---- Helpers -----------------------------------------------------------------------

def _epley_1rm(weight: float, reps: int) -> float:
    if reps <= 0 or weight <= 0:
        return 0.0
    return weight if reps == 1 else weight * (1 + reps / 30)


def _clean_sets(sets: List[SetLog]) -> List[dict]:
    # Drop empty rows the UI leaves behind (no reps entered).
    return [s.model_dump() for s in sets if s.reps > 0]


def _owned_sessions(db: Session, user: models.User):
    """Sessions belonging to the user: owned directly, or (older rows) through their plan."""
    return (
        db.query(models.WorkoutSession)
        .outerjoin(models.WorkoutPlan, models.WorkoutSession.plan_id == models.WorkoutPlan.id)
        .filter(or_(models.WorkoutSession.user_id == user.id, models.WorkoutPlan.user_id == user.id))
    )


def _get_session(db: Session, user: models.User, session_id: int) -> models.WorkoutSession:
    s = _owned_sessions(db, user).filter(models.WorkoutSession.id == session_id).first()
    if s is None:
        raise HTTPException(status_code=404, detail="Workout session not found")
    return s


def _active_plan(db: Session, user: models.User) -> Optional[models.WorkoutPlan]:
    return (
        db.query(models.WorkoutPlan)
        .filter(models.WorkoutPlan.user_id == user.id, models.WorkoutPlan.active.is_(True))
        .order_by(models.WorkoutPlan.id.desc())
        .first()
    )


def _validate_exercises(db: Session, logs: List[ExerciseLog]):
    ids = {l.exercise_id for l in logs}
    found = {e.id for e in db.query(models.Exercise.id).filter(models.Exercise.id.in_(ids)).all()} if ids else set()
    unknown = sorted(ids - found)
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown exercise id(s): {unknown}")


def _write_logs(db: Session, session: models.WorkoutSession, logs: List[ExerciseLog], fallback_notes: Optional[str]):
    for ex in logs:
        sets = _clean_sets(ex.sets)
        if not sets:
            continue
        db.add(models.WorkoutLog(
            session_id=session.id,
            exercise_id=ex.exercise_id,
            sets=sets,
            notes=ex.notes or fallback_notes,
        ))


def _session_out(session: models.WorkoutSession) -> dict:
    exercises = []
    volume = 0.0
    total_sets = 0
    for log in session.logs:
        sets = log.sets or []
        ex_volume = sum((s.get("weight") or 0) * (s.get("reps") or 0) for s in sets)
        volume += ex_volume
        total_sets += len(sets)
        exercises.append({
            "log_id": log.id,
            "exercise_id": log.exercise_id,
            "name": log.exercise.name if log.exercise else None,
            "sets": sets,
            "notes": log.notes,
            "volume_kg": round(ex_volume, 1),
        })
    return {
        "id": session.id,
        "date": session.date,
        "name": session.name,
        "plan_id": session.plan_id,
        "template_session_index": session.template_session_index,
        "completed": session.completed,
        "exercises": exercises,
        "total_sets": total_sets,
        "volume_kg": round(volume, 1),
    }


def _last_performance(db: Session, user: models.User, exercise_ids: List[int]) -> Dict[int, dict]:
    """Most recent logged sets for each exercise, used for 'last time' hints."""
    if not exercise_ids:
        return {}
    session_ids = _owned_sessions(db, user).with_entities(models.WorkoutSession.id).subquery()
    rows = (
        db.query(models.WorkoutLog, models.WorkoutSession.date)
        .join(models.WorkoutSession, models.WorkoutLog.session_id == models.WorkoutSession.id)
        .filter(
            models.WorkoutLog.exercise_id.in_(exercise_ids),
            models.WorkoutLog.session_id.in_(session_ids.select()),
        )
        .order_by(models.WorkoutSession.date.desc(), models.WorkoutLog.id.desc())
        .all()
    )
    out: Dict[int, dict] = {}
    for log, day in rows:
        if log.exercise_id not in out:
            out[log.exercise_id] = {"date": day, "sets": log.sets or []}
    return out


# ---- Exercises & templates ---------------------------------------------------------

@router.get("/exercises", response_model=List[ExerciseOut])
def list_exercises(
    q: Optional[str] = Query(None, max_length=100),
    muscle_group: Optional[str] = Query(None, max_length=50),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    query = db.query(models.Exercise)
    if q:
        pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter(models.Exercise.name.ilike(pattern, escape="\\"))
    if muscle_group:
        query = query.filter(func.lower(models.Exercise.muscle_group) == muscle_group.strip().lower())
    return query.order_by(models.Exercise.name).limit(200).all()


@router.get("/templates")
def list_templates(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return [
        {
            "id": t.id,
            "name": t.name,
            "description": t.description,
            "sessions": [s.get("name") for s in (t.config or {}).get("sessions", [])],
        }
        for t in db.query(models.WorkoutTemplate).order_by(models.WorkoutTemplate.id).all()
    ]


# ---- Plan ------------------------------------------------------------------------

@router.post("/plan")
def assign_plan(plan_req: WorkoutPlanCreate, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    template = db.query(models.WorkoutTemplate).filter(models.WorkoutTemplate.id == plan_req.template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    db.query(models.WorkoutPlan).filter(models.WorkoutPlan.user_id == user.id).update({"active": False})
    new_plan = models.WorkoutPlan(
        user_id=user.id,
        start_date=date_type.today(),
        active=True,
        schedule={**(template.config or {}), "template_id": template.id, "template_name": template.name},
    )
    db.add(new_plan)
    db.commit()
    return {"status": "Plan assigned", "plan_id": new_plan.id}


@router.get("/today")
def get_today_workout(
    date: Optional[date_type] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """The next session of the active plan, rotating A -> B -> A based on what was logged.

    If a session from the plan was already logged today, that one is returned with
    `completed_today: true` instead of moving on to the next. Pass `date` as the
    user's local date; it defaults to the server's.
    """
    plan = _active_plan(db, user)
    if not plan:
        return None
    sessions_config = (plan.schedule or {}).get("sessions", [])
    if not sessions_config:
        return None

    last = (
        db.query(models.WorkoutSession)
        .filter(models.WorkoutSession.plan_id == plan.id, models.WorkoutSession.template_session_index.isnot(None))
        .order_by(models.WorkoutSession.date.desc(), models.WorkoutSession.id.desc())
        .first()
    )
    today = date or date_type.today()
    completed_today = last is not None and last.date == today
    if last is None:
        index = 0
    elif completed_today:
        index = last.template_session_index % len(sessions_config)
    else:
        index = (last.template_session_index + 1) % len(sessions_config)

    config = sessions_config[index]
    names = config.get("exercises", [])
    by_name = {
        e.name.lower(): e
        for e in db.query(models.Exercise).filter(func.lower(models.Exercise.name).in_([n.lower() for n in names])).all()
    }
    resolved = [by_name[n.lower()] for n in names if n.lower() in by_name]
    last_perf = _last_performance(db, user, [e.id for e in resolved])

    return {
        "plan_id": plan.id,
        "template_session_index": index,
        "session_name": config.get("name"),
        "completed_today": completed_today,
        "completed_session_id": last.id if completed_today else None,
        "exercises": [
            {
                "id": e.id,
                "name": e.name,
                "muscle_group": e.muscle_group,
                "target": config.get("target", "3 x 8-12"),
                "last_time": last_perf.get(e.id),
            }
            for e in resolved
        ],
        # Exercise names in the template that aren't in the exercise database.
        "unresolved_exercises": [n for n in names if n.lower() not in by_name],
    }


# ---- Sessions ----------------------------------------------------------------------

@router.post("/log", status_code=201)
def log_workout(body: SessionLogCreate, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if not any(_clean_sets(ex.sets) for ex in body.logs):
        raise HTTPException(status_code=400, detail="Log at least one set with reps")
    _validate_exercises(db, body.logs)

    day = body.date or date_type.today()
    if dates.is_future(day):
        raise HTTPException(status_code=400, detail="Can't log a workout in the future")

    plan = _active_plan(db, user)
    index = body.template_session_index
    name = body.name
    if plan is not None and index is not None:
        sessions_config = (plan.schedule or {}).get("sessions", [])
        if index >= len(sessions_config):
            raise HTTPException(status_code=400, detail="template_session_index is out of range for the active plan")
        name = name or sessions_config[index].get("name")
    else:
        index = None  # Free workout, not part of the plan rotation.

    session = models.WorkoutSession(
        user_id=user.id,
        plan_id=plan.id if plan and index is not None else None,
        template_session_index=index,
        date=day,
        completed=True,
        name=name or "Workout",
    )
    db.add(session)
    db.flush()
    _write_logs(db, session, body.logs, body.notes)
    db.commit()
    db.refresh(session)
    return {"status": "Logged", "session_id": session.id, "session": _session_out(session)}


@router.get("/history")
def workout_history(
    limit: int = Query(20, ge=1, le=100),
    before: Optional[date_type] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    q = _owned_sessions(db, user)
    if before:
        q = q.filter(models.WorkoutSession.date < before)
    sessions = q.order_by(models.WorkoutSession.date.desc(), models.WorkoutSession.id.desc()).limit(limit).all()
    return [_session_out(s) for s in sessions]


@router.get("/sessions/{session_id}")
def get_session(session_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return _session_out(_get_session(db, user, session_id))


@router.patch("/sessions/{session_id}")
def update_session(
    session_id: int, body: SessionUpdate, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)
):
    session = _get_session(db, user, session_id)
    if body.date is not None:
        if dates.is_future(body.date):
            raise HTTPException(status_code=400, detail="Can't move a workout into the future")
        session.date = body.date
    if body.name is not None:
        session.name = body.name
    if body.logs is not None:
        if not any(_clean_sets(ex.sets) for ex in body.logs):
            raise HTTPException(status_code=400, detail="A session needs at least one set; delete it instead")
        _validate_exercises(db, body.logs)
        for log in list(session.logs):
            db.delete(log)
        db.flush()
        _write_logs(db, session, body.logs, body.notes)
    elif body.notes is not None:
        for log in session.logs:
            log.notes = body.notes
    db.commit()
    db.refresh(session)
    return _session_out(session)


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    session = _get_session(db, user, session_id)
    for log in list(session.logs):
        db.delete(log)
    db.delete(session)
    db.commit()


@router.get("/exercises/{exercise_id}/history")
def exercise_history(
    exercise_id: int,
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """A lift's recent sessions plus personal records (heaviest set, best estimated 1RM)."""
    exercise = db.query(models.Exercise).filter(models.Exercise.id == exercise_id).first()
    if exercise is None:
        raise HTTPException(status_code=404, detail="Exercise not found")

    session_ids = _owned_sessions(db, user).with_entities(models.WorkoutSession.id).subquery()
    rows = (
        db.query(models.WorkoutLog, models.WorkoutSession.date)
        .join(models.WorkoutSession, models.WorkoutLog.session_id == models.WorkoutSession.id)
        .filter(models.WorkoutLog.exercise_id == exercise_id, models.WorkoutLog.session_id.in_(session_ids.select()))
        .order_by(models.WorkoutSession.date.desc(), models.WorkoutLog.id.desc())
        .all()
    )

    best_weight = None
    best_e1rm = None
    entries = []
    for log, day in rows:
        sets = log.sets or []
        top_e1rm = 0.0
        for s in sets:
            w, r = s.get("weight") or 0, s.get("reps") or 0
            e1rm = _epley_1rm(w, r)
            top_e1rm = max(top_e1rm, e1rm)
            if r > 0 and (best_weight is None or w > best_weight["weight"]):
                best_weight = {"weight": w, "reps": r, "date": day}
            if e1rm > 0 and (best_e1rm is None or e1rm > best_e1rm["e1rm"]):
                best_e1rm = {"e1rm": round(e1rm, 1), "weight": w, "reps": r, "date": day}
        if len(entries) < limit:
            entries.append({"date": day, "session_id": log.session_id, "sets": sets, "best_e1rm": round(top_e1rm, 1)})

    return {
        "exercise": ExerciseOut.model_validate(exercise),
        "records": {"heaviest_set": best_weight, "best_estimated_1rm": best_e1rm},
        "sessions": entries,
    }
