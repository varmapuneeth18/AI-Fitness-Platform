from datetime import date as date_type
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import dates
import models
import targets as targets_mod
from database import get_db
from dependencies import get_current_user, get_or_create_profile

router = APIRouter(tags=["profile"])


class CustomTargets(BaseModel):
    calories: Optional[float] = Field(None, gt=0, le=10000)
    protein_g: Optional[float] = Field(None, ge=0, le=1000)
    carbs_g: Optional[float] = Field(None, ge=0, le=2000)
    fat_g: Optional[float] = Field(None, ge=0, le=1000)
    fiber_g: Optional[float] = Field(None, ge=0, le=200)


class ProfileOut(BaseModel):
    email: str
    full_name: Optional[str] = None
    age: Optional[int] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    sex: Optional[str] = None
    activity_level: Optional[models.ActivityLevel] = None
    goal: Optional[models.GoalType] = None
    dietary_restrictions: List[str] = []
    equipment: List[str] = []
    custom_targets: Optional[CustomTargets] = None
    onboarding_complete: bool


class ProfileUpdate(BaseModel):
    """Partial update: only fields that are sent are changed."""
    full_name: Optional[str] = Field(None, max_length=120)
    age: Optional[int] = Field(None, ge=13, le=110)
    height_cm: Optional[float] = Field(None, ge=90, le=260)
    weight_kg: Optional[float] = Field(None, ge=25, le=400)
    sex: Optional[Literal["male", "female", "other"]] = None
    activity_level: Optional[models.ActivityLevel] = None
    goal: Optional[models.GoalType] = None
    dietary_restrictions: Optional[List[str]] = None
    equipment: Optional[List[str]] = None
    # Send null to clear all overrides and go back to computed targets.
    custom_targets: Optional[CustomTargets] = None
    # The user's local date, used when a weight change is recorded in the history.
    today: Optional[date_type] = None


def _profile_out(user: models.User, profile: models.Profile) -> ProfileOut:
    return ProfileOut(
        email=user.email,
        full_name=profile.full_name,
        age=profile.age,
        height_cm=profile.height_cm,
        weight_kg=profile.weight_kg,
        sex=profile.sex,
        activity_level=profile.activity_level,
        goal=profile.goal,
        dietary_restrictions=profile.dietary_restrictions or [],
        equipment=profile.equipment or [],
        custom_targets=profile.custom_targets,
        onboarding_complete=not targets_mod.missing_fields(profile),
    )


@router.get("/profile", response_model=ProfileOut)
def get_profile(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return _profile_out(user, get_or_create_profile(user, db))


@router.patch("/profile", response_model=ProfileOut)
def update_profile(body: ProfileUpdate, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    profile = get_or_create_profile(user, db)
    changes = body.model_dump(exclude_unset=True)
    local_today = changes.pop("today", None)
    if local_today is not None and dates.is_future(local_today):
        raise HTTPException(status_code=400, detail="Invalid date")
    for field, value in changes.items():
        if field == "custom_targets":
            value = {k: v for k, v in (value or {}).items() if v is not None} or None
        setattr(profile, field, value)

    # Changing the current weight on the profile also records it in the weight history.
    if "weight_kg" in changes and changes["weight_kg"] is not None:
        _upsert_weight(db, user.id, local_today or date_type.today(), changes["weight_kg"])

    db.commit()
    db.refresh(profile)
    return _profile_out(user, profile)


@router.get("/profile/targets")
def get_targets(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return targets_mod.compute_targets(get_or_create_profile(user, db))


# ---- Body weight -----------------------------------------------------------------

class WeightIn(BaseModel):
    weight_kg: float = Field(..., ge=25, le=400)
    date: Optional[date_type] = None
    body_fat_pct: Optional[float] = Field(None, ge=2, le=70)


class WeightOut(BaseModel):
    id: int
    date: date_type
    weight_kg: float
    body_fat_pct: Optional[float] = None

    model_config = {"from_attributes": True}


def _upsert_weight(db: Session, user_id: int, day: date_type, weight_kg: float, body_fat_pct: Optional[float] = None):
    """One weigh-in per day: a second entry for the same day replaces the first."""
    entry = db.query(models.BodyMetric).filter(
        models.BodyMetric.user_id == user_id, models.BodyMetric.date == day
    ).first()
    if entry is None:
        entry = models.BodyMetric(user_id=user_id, date=day, measurements={})
        db.add(entry)
    entry.weight_kg = weight_kg
    if body_fat_pct is not None:
        entry.body_fat_pct = body_fat_pct
    return entry


@router.post("/body/weight", response_model=WeightOut)
def log_weight(body: WeightIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    day = body.date or date_type.today()
    if dates.is_future(day):
        raise HTTPException(status_code=400, detail="Can't log a weight in the future")
    entry = _upsert_weight(db, user.id, day, body.weight_kg, body.body_fat_pct)

    # Keep the profile's current weight in step with the most recent weigh-in,
    # so calorie targets follow the user's weight.
    db.flush()
    latest = db.query(models.BodyMetric).filter(models.BodyMetric.user_id == user.id).order_by(
        models.BodyMetric.date.desc()
    ).first()
    if latest is not None and latest.date <= day:
        get_or_create_profile(user, db).weight_kg = body.weight_kg

    db.commit()
    db.refresh(entry)
    return entry


@router.get("/body/weight", response_model=List[WeightOut])
def list_weights(
    start: Optional[date_type] = None,
    end: Optional[date_type] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    q = db.query(models.BodyMetric).filter(models.BodyMetric.user_id == user.id)
    if start:
        q = q.filter(models.BodyMetric.date >= start)
    if end:
        q = q.filter(models.BodyMetric.date <= end)
    return q.order_by(models.BodyMetric.date.asc()).all()


@router.delete("/body/weight/{entry_id}", status_code=204)
def delete_weight(entry_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    entry = db.query(models.BodyMetric).filter(
        models.BodyMetric.id == entry_id, models.BodyMetric.user_id == user.id
    ).first()
    if entry is None:
        raise HTTPException(status_code=404, detail="Entry not found")
    db.delete(entry)
    db.commit()
