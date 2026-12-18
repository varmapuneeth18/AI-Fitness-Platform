from datetime import date as date_type
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

import models
import dates
import targets as targets_mod
import usda
from database import get_db
from dependencies import get_current_user, get_or_create_profile

router = APIRouter(
    prefix="/nutrition",
    tags=["nutrition"],
)

MEALS = ("Breakfast", "Lunch", "Dinner", "Snack")
MealType = Literal["Breakfast", "Lunch", "Dinner", "Snack"]


def _normalize_meal(v):
    if isinstance(v, str):
        v = v.strip().capitalize()
    return v


class FoodItemResponse(BaseModel):
    id: int
    name: str
    brand: Optional[str] = None
    calories_per_100g: float
    protein_per_100g: float
    carbs_per_100g: float
    fat_per_100g: float
    fiber_per_100g: Optional[float] = None
    sugar_per_100g: Optional[float] = None
    sodium_mg_per_100g: Optional[float] = None
    serving_size_g: Optional[float] = None
    serving_unit: Optional[str] = None
    is_custom: bool = False
    unit: str = "100g"

    @classmethod
    def of(cls, item: models.FoodItem) -> "FoodItemResponse":
        return cls(
            id=item.id,
            name=item.name,
            brand=item.brand,
            calories_per_100g=item.calories_per_100g or 0,
            protein_per_100g=item.protein_per_100g or 0,
            carbs_per_100g=item.carbs_per_100g or 0,
            fat_per_100g=item.fat_per_100g or 0,
            fiber_per_100g=item.fiber_per_100g,
            sugar_per_100g=item.sugar_per_100g,
            sodium_mg_per_100g=item.sodium_mg_per_100g,
            serving_size_g=item.serving_size_g,
            serving_unit=item.serving_unit,
            is_custom=item.created_by_user_id is not None,
        )


class FoodCreate(BaseModel):
    """A user's own food. Nutrition is entered per serving, the way it's printed on a label."""
    name: str = Field(..., min_length=1, max_length=120)
    brand: Optional[str] = Field(None, max_length=120)
    serving_size_g: float = Field(..., gt=0, le=5000)
    serving_unit: Optional[str] = Field(None, max_length=40)
    calories: float = Field(..., ge=0, le=10000)
    protein_g: float = Field(0, ge=0, le=1000)
    carbs_g: float = Field(0, ge=0, le=1000)
    fat_g: float = Field(0, ge=0, le=1000)
    fiber_g: Optional[float] = Field(None, ge=0, le=500)
    sugar_g: Optional[float] = Field(None, ge=0, le=1000)
    sodium_mg: Optional[float] = Field(None, ge=0, le=100000)


class FoodLogCreate(BaseModel):
    food_item_id: int
    # Give either grams or a number of servings of the food's serving size.
    quantity_g: Optional[float] = Field(None, gt=0, le=10000)
    servings: Optional[float] = Field(None, gt=0, le=100)
    meal_type: MealType = "Snack"
    date: Optional[date_type] = None

    @field_validator("meal_type", mode="before")
    @classmethod
    def normalize_meal(cls, v):
        return _normalize_meal(v)


class FoodLogUpdate(BaseModel):
    quantity_g: Optional[float] = Field(None, gt=0, le=10000)
    meal_type: Optional[MealType] = None
    date: Optional[date_type] = None

    @field_validator("meal_type", mode="before")
    @classmethod
    def normalize_meal(cls, v):
        return _normalize_meal(v)


class FoodLogResponse(BaseModel):
    id: int
    food_item: FoodItemResponse
    quantity_g: float
    calories: float
    protein: float
    carbs: float
    fat: float
    fiber: Optional[float] = None
    sugar: Optional[float] = None
    sodium_mg: Optional[float] = None
    meal_type: str
    date: date_type


NUTRIENT_FIELDS = {
    "calories": "calories_per_100g",
    "protein": "protein_per_100g",
    "carbs": "carbs_per_100g",
    "fat": "fat_per_100g",
    "fiber": "fiber_per_100g",
    "sugar": "sugar_per_100g",
    "sodium_mg": "sodium_mg_per_100g",
}


def _log_response(log: models.FoodLog) -> FoodLogResponse:
    item = log.food_item
    ratio = log.quantity_g / 100.0
    nutrients = {}
    for out, col in NUTRIENT_FIELDS.items():
        per100 = getattr(item, col)
        nutrients[out] = None if per100 is None else round(per100 * ratio, 1)
    for core in ("calories", "protein", "carbs", "fat"):
        nutrients[core] = nutrients[core] or 0.0
    return FoodLogResponse(
        id=log.id,
        food_item=FoodItemResponse.of(item),
        quantity_g=log.quantity_g,
        meal_type=log.meal_type,
        date=log.date,
        **nutrients,
    )


def _visible_foods(db: Session, user: models.User):
    """Shared foods plus this user's own custom foods."""
    return db.query(models.FoodItem).filter(
        or_(models.FoodItem.created_by_user_id.is_(None), models.FoodItem.created_by_user_id == user.id)
    )


def _get_log(db: Session, user: models.User, log_id: int) -> models.FoodLog:
    log = db.query(models.FoodLog).filter(models.FoodLog.id == log_id, models.FoodLog.user_id == user.id).first()
    if log is None:
        raise HTTPException(status_code=404, detail="Log entry not found")
    return log


def _check_not_future(day: date_type):
    if dates.is_future(day):
        raise HTTPException(status_code=400, detail="Can't log food for a future date")


@router.get("/search", response_model=List[FoodItemResponse])
def search_food(
    q: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    foods = (
        _visible_foods(db, user)
        .filter(models.FoodItem.name.ilike(pattern, escape="\\"))
        # The user's own foods first, then shorter (closer) names.
        .order_by(models.FoodItem.created_by_user_id.is_(None), func.length(models.FoodItem.name))
        .limit(limit)
        .all()
    )
    # Few local matches: look the food up in USDA FoodData Central and keep what it finds.
    if len(foods) < 5:
        seen = {f.id for f in foods}
        for item in usda.search_and_store(db, q, limit=10):
            if item.id not in seen and len(foods) < limit:
                foods.append(item)
                seen.add(item.id)
    return [FoodItemResponse.of(f) for f in foods]


@router.get("/recent", response_model=List[FoodItemResponse])
def recent_foods(
    limit: int = Query(10, ge=1, le=30),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Foods this user logged most recently, for one-tap re-logging."""
    rows = (
        db.query(models.FoodLog.food_item_id, func.max(models.FoodLog.id).label("last_id"))
        .filter(models.FoodLog.user_id == user.id)
        .group_by(models.FoodLog.food_item_id)
        .order_by(func.max(models.FoodLog.id).desc())
        .limit(limit)
        .all()
    )
    ids = [r.food_item_id for r in rows]
    items = {f.id: f for f in db.query(models.FoodItem).filter(models.FoodItem.id.in_(ids)).all()} if ids else {}
    return [FoodItemResponse.of(items[i]) for i in ids if i in items]


@router.post("/foods", response_model=FoodItemResponse, status_code=201)
def create_food(body: FoodCreate, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    per100 = 100.0 / body.serving_size_g

    def scaled(v):
        return None if v is None else round(v * per100, 3)

    item = models.FoodItem(
        name=body.name.strip(),
        brand=body.brand,
        serving_size_g=body.serving_size_g,
        serving_unit=body.serving_unit,
        calories_per_100g=scaled(body.calories),
        protein_per_100g=scaled(body.protein_g),
        carbs_per_100g=scaled(body.carbs_g),
        fat_per_100g=scaled(body.fat_g),
        fiber_per_100g=scaled(body.fiber_g),
        sugar_per_100g=scaled(body.sugar_g),
        sodium_mg_per_100g=scaled(body.sodium_mg),
        created_by_user_id=user.id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return FoodItemResponse.of(item)


@router.post("/log", response_model=FoodLogResponse, status_code=201)
def log_food(body: FoodLogCreate, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    food_item = _visible_foods(db, user).filter(models.FoodItem.id == body.food_item_id).first()
    if not food_item:
        raise HTTPException(status_code=404, detail="Food item not found")

    if body.quantity_g is not None:
        quantity_g = body.quantity_g
    elif body.servings is not None:
        if not food_item.serving_size_g:
            raise HTTPException(status_code=400, detail="This food has no serving size; give quantity_g instead")
        quantity_g = body.servings * food_item.serving_size_g
    else:
        # Default to one serving if the food has one, otherwise 100 g.
        quantity_g = food_item.serving_size_g or 100.0

    day = body.date or date_type.today()
    _check_not_future(day)

    log = models.FoodLog(
        user_id=user.id,
        food_item_id=food_item.id,
        quantity_g=quantity_g,
        meal_type=body.meal_type,
        date=day,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return _log_response(log)


class QuickAdd(BaseModel):
    """Log a food by its totals alone: a restaurant meal, a homemade dish, a photo estimate."""
    name: str = Field(..., min_length=1, max_length=120)
    calories: float = Field(..., ge=0, le=10000)
    protein_g: float = Field(0, ge=0, le=1000)
    carbs_g: float = Field(0, ge=0, le=1000)
    fat_g: float = Field(0, ge=0, le=1000)
    fiber_g: Optional[float] = Field(None, ge=0, le=500)
    # Weight of the portion, if known. Without it the entry counts as one 100 g "portion".
    grams: Optional[float] = Field(None, gt=0, le=5000)
    meal_type: MealType = "Snack"
    date: Optional[date_type] = None

    @field_validator("meal_type", mode="before")
    @classmethod
    def normalize_meal(cls, v):
        return _normalize_meal(v)


@router.post("/quick-add", response_model=FoodLogResponse, status_code=201)
def quick_add(body: QuickAdd, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    day = body.date or date_type.today()
    _check_not_future(day)
    grams = body.grams or 100.0
    per100 = 100.0 / grams

    def scaled(v):
        return None if v is None else round(v * per100, 3)

    # Saved as one of the user's own foods, so it shows up in recents and search for next time.
    item = models.FoodItem(
        name=body.name.strip(),
        serving_size_g=grams,
        serving_unit=None if body.grams else "portion",
        calories_per_100g=scaled(body.calories),
        protein_per_100g=scaled(body.protein_g),
        carbs_per_100g=scaled(body.carbs_g),
        fat_per_100g=scaled(body.fat_g),
        fiber_per_100g=scaled(body.fiber_g),
        created_by_user_id=user.id,
    )
    db.add(item)
    db.flush()
    log = models.FoodLog(user_id=user.id, food_item_id=item.id, quantity_g=grams, meal_type=body.meal_type, date=day)
    db.add(log)
    db.commit()
    db.refresh(log)
    return _log_response(log)


class CopyMeals(BaseModel):
    from_date: date_type
    to_date: date_type
    # Copy just this meal; all meals when left out.
    meal_type: Optional[MealType] = None

    @field_validator("meal_type", mode="before")
    @classmethod
    def normalize_meal(cls, v):
        return _normalize_meal(v)


@router.post("/copy", response_model=List[FoodLogResponse], status_code=201)
def copy_meals(body: CopyMeals, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Copy entries from one day to another, e.g. 'same breakfast as yesterday'."""
    _check_not_future(body.to_date)
    if body.from_date == body.to_date:
        raise HTTPException(status_code=400, detail="Pick a different day to copy from")
    q = db.query(models.FoodLog).filter(models.FoodLog.user_id == user.id, models.FoodLog.date == body.from_date)
    if body.meal_type:
        q = q.filter(models.FoodLog.meal_type == body.meal_type)
    source = q.order_by(models.FoodLog.id).all()
    if not source:
        raise HTTPException(status_code=404, detail="Nothing logged to copy")
    copies = [
        models.FoodLog(user_id=user.id, food_item_id=s.food_item_id, quantity_g=s.quantity_g,
                       meal_type=s.meal_type, date=body.to_date)
        for s in source
    ]
    db.add_all(copies)
    db.commit()
    for c in copies:
        db.refresh(c)
    return [_log_response(c) for c in copies]


@router.patch("/log/{log_id}", response_model=FoodLogResponse)
def update_log(
    log_id: int, body: FoodLogUpdate, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)
):
    log = _get_log(db, user, log_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("date") is not None:
        _check_not_future(changes["date"])
    for field, value in changes.items():
        if value is not None:
            setattr(log, field, value)
    db.commit()
    db.refresh(log)
    return _log_response(log)


@router.delete("/log/{log_id}", status_code=204)
def delete_log(log_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    db.delete(_get_log(db, user, log_id))
    db.commit()


def _day_logs(db: Session, user: models.User, day: date_type) -> List[FoodLogResponse]:
    logs = (
        db.query(models.FoodLog)
        .filter(models.FoodLog.user_id == user.id, models.FoodLog.date == day)
        .order_by(models.FoodLog.id)
        .all()
    )
    return [_log_response(l) for l in logs]


@router.get("/day")
def get_day(
    date: Optional[date_type] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Everything for one day's food diary: entries by meal, totals, targets and what's left."""
    day = date or date_type.today()
    entries = _day_logs(db, user, day)

    totals = {}
    for key in ("calories", "protein", "carbs", "fat", "fiber", "sugar", "sodium_mg"):
        values = [getattr(e, key) for e in entries if getattr(e, key) is not None]
        totals[key] = round(sum(values), 1)

    meals = {m: [] for m in MEALS}
    for e in entries:
        meals.setdefault(e.meal_type, []).append(e)
    meal_calories = {m: round(sum(e.calories for e in items), 1) for m, items in meals.items()}

    target_info = targets_mod.compute_targets(get_or_create_profile(user, db))
    t = target_info["targets"]
    remaining = {}
    for total_key, target_key in (
        ("calories", "calories"), ("protein", "protein_g"), ("carbs", "carbs_g"), ("fat", "fat_g"), ("fiber", "fiber_g")
    ):
        if target_key in t:
            remaining[total_key] = round(t[target_key] - totals[total_key], 1)

    return {
        "date": day,
        "meals": meals,
        "meal_calories": meal_calories,
        "totals": totals,
        "targets": t,
        "targets_complete": target_info["complete"],
        "remaining": remaining,
    }


@router.get("/today", response_model=List[FoodLogResponse])
def get_daily_logs(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Today's entries as a flat list. Prefer GET /nutrition/day."""
    return _day_logs(db, user, date_type.today())


@router.post("/analyze-image")
async def analyze_food_image(file: UploadFile = File(...), user: models.User = Depends(get_current_user)):
    # Placeholder until real photo recognition lands (vision model, planned for the coach work).
    # Flagged as a mock so the UI can say so instead of presenting it as a real detection.
    return {
        "mock": True,
        "detected_items": [
            {
                "name": "Grilled Chicken Salad",
                "calories_per_100g": 150,
                "protein_per_100g": 12,
                "carbs_per_100g": 5,
                "fat_per_100g": 8,
                "estimated_weight_g": 350,
            }
        ],
        "message": "Photo recognition isn't available yet. Search for the food to log it.",
    }
