"""FastAPI entry point and JSON API for the nutrition-load prototype."""

from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from sqlalchemy import delete, func, select

from database import SessionLocal
from models import ExerciseLog, Food, FoodLog, Profile
from domain.deviation import daily_intake, deviation
from domain.load import acute_load, chronic_load, load_ratio, session_rpe
from domain.nutrition import HIGH_RATIO, LOW_RATIO, bmr, targets
from domain.resolver import log_food

BASE = Path(__file__).resolve().parent
TEMPLATES = Jinja2Templates(directory=str(BASE / "templates"))
USER_ID = 1
DEFAULT_DATE = "2026-11-28"

app = FastAPI(title="Training-Load-Driven Nutrition Prototype")


class FoodInput(BaseModel):
    """Payload for logging one free-text food entry."""

    raw_text: str = Field(..., min_length=1, max_length=120)
    on_date: str = DEFAULT_DATE


class ExerciseInput(BaseModel):
    """Payload for logging one session-RPE workout."""

    duration_min: float = Field(..., gt=0, le=600)
    rpe: float = Field(..., ge=1, le=10)
    on_date: str = DEFAULT_DATE


def _parse_date(value):
    """Validate an ISO YYYY-MM-DD date string."""
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Date must use YYYY-MM-DD") from exc


def _load_phase(ratio):
    """Classify an acute:chronic load ratio into a display phase."""
    if ratio is None:
        return "baseline"
    if ratio >= HIGH_RATIO:
        return "high"
    if ratio <= LOW_RATIO:
        return "deload"
    return "normal"


def _get_profile(session):
    """Fetch the active user's physical profile."""
    stmt = select(
        Profile.weight_kg, Profile.height_cm, Profile.age, Profile.sex, Profile.activity_factor
    ).where(Profile.user_id == USER_ID)
    row = session.execute(stmt).mappings().one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return dict(row)


def _day_snapshot(session, profile, resting, day_str):
    """Compute load, dynamic targets, fixed targets and deviations for one day."""
    acute = acute_load(session, USER_ID, day_str, metric="session_rpe")
    chronic = chronic_load(session, USER_ID, day_str, metric="session_rpe")
    ratio = load_ratio(acute, chronic)

    fixed_t = targets(profile["weight_kg"], resting, profile["activity_factor"], None)
    dyn_t = targets(profile["weight_kg"], resting, profile["activity_factor"], ratio)

    intake = daily_intake(session, USER_ID, day_str)
    fixed_dev = deviation(intake["energy_kcal"], intake["protein_g"], intake["carb_g"], fixed_t)
    dyn_dev = deviation(intake["energy_kcal"], intake["protein_g"], intake["carb_g"], dyn_t)

    false_green = (
        fixed_dev["protein_g"]["status"] != "under"
        and dyn_dev["protein_g"]["status"] == "under"
    )

    return {
        "date": day_str,
        "load": {
            "acute": acute,
            "chronic": chronic,
            "ratio": ratio,
            "phase": _load_phase(ratio),
        },
        "fixed_targets": fixed_t,
        "dynamic_targets": dyn_t,
        "intake": intake,
        "deviation": dyn_dev,
        "fixed_deviation": fixed_dev,
        "false_green": false_green,
    }


@app.get("/", response_class=HTMLResponse)
def index(request: Request, on_date: str = DEFAULT_DATE):
    """Serve the single-page web prototype."""
    _parse_date(on_date)
    return TEMPLATES.TemplateResponse(
        request,
        "index.html",
        {"default_date": on_date},
    )


@app.get("/api/summary")
def summary(on_date: str = DEFAULT_DATE, days: int = 28):
    """Return daily summary, logs and multi-day trend series."""
    end_day = _parse_date(on_date)
    span = max(7, min(days, 60))

    with SessionLocal() as session:
        profile = _get_profile(session)
        resting = bmr(profile["weight_kg"], profile["height_cm"], profile["age"], profile["sex"])
        today = _day_snapshot(session, profile, resting, on_date)

        food_query = (
            select(FoodLog.id, FoodLog.logged_at, FoodLog.raw_text, Food.name,
                   FoodLog.quantity_g, FoodLog.kcal, FoodLog.protein_g, FoodLog.carb_g,
                   FoodLog.confidence, FoodLog.method)
            .outerjoin(Food)
            .where(FoodLog.user_id == USER_ID, func.date(FoodLog.logged_at) == end_day.isoformat())
            .order_by(FoodLog.logged_at.desc(), FoodLog.id.desc())
        )
        food_rows = session.execute(food_query).mappings().all()

        today["incomplete_food_count"] = sum(
            any(row[key] is None for key in ("kcal", "protein_g", "carb_g"))
            for row in food_rows
        )

        exercise_query = (
            select(ExerciseLog.id, ExerciseLog.performed_at, ExerciseLog.duration_min, ExerciseLog.rpe)
            .where(ExerciseLog.user_id == USER_ID, func.date(ExerciseLog.performed_at) == end_day.isoformat())
            .order_by(ExerciseLog.performed_at.desc(), ExerciseLog.id.desc())
        )
        ex_rows = session.execute(exercise_query).mappings()

        exercise_logs = [
            {
                "id": r["id"],
                "performed_at": r["performed_at"],
                "duration_min": r["duration_min"],
                "rpe": r["rpe"],
                "session_rpe": session_rpe(r["rpe"], r["duration_min"]),
            }
            for r in ex_rows
        ]

        start_day = end_day - timedelta(days=span - 1)
        series = []
        for offset in range(span):
            d_str = (start_day + timedelta(days=offset)).isoformat()
            snap = today if d_str == on_date else _day_snapshot(session, profile, resting, d_str)
            series.append(
                {
                    "date": d_str,
                    "ratio": snap["load"]["ratio"],
                    "phase": snap["load"]["phase"],
                    "protein_intake": snap["intake"]["protein_g"],
                    "protein_dynamic": snap["dynamic_targets"]["protein_g"],
                    "protein_fixed": snap["fixed_targets"]["protein_g"],
                    "carb_intake": snap["intake"]["carb_g"],
                    "carb_dynamic": snap["dynamic_targets"]["carb_g"],
                    "energy_intake": snap["intake"]["energy_kcal"],
                    "energy_dynamic": snap["dynamic_targets"]["energy_kcal"],
                    "false_green": snap["false_green"],
                }
            )

        food_count = session.scalar(select(func.count()).select_from(Food))

        return {
            "profile": profile,
            "today": today,
            "food_logs": [dict(r) for r in food_rows],
            "exercise_logs": exercise_logs,
            "series": series,
            "food_count": food_count,
        }


@app.post("/api/food")
def add_food(payload: FoodInput):
    """Resolve and store a free-text food entry."""
    _parse_date(payload.on_date)
    with SessionLocal.begin() as session:
        result = log_food(session, USER_ID, payload.raw_text.strip(), f"{payload.on_date}T12:00:00")
        return result


@app.post("/api/exercise")
def add_exercise(payload: ExerciseInput):
    """Store a session-RPE training session."""
    _parse_date(payload.on_date)
    with SessionLocal.begin() as session:
        session.add(ExerciseLog(
            user_id=USER_ID, performed_at=f"{payload.on_date}T18:00:00",
            duration_min=payload.duration_min, rpe=payload.rpe,
        ))
        return {
            "on_date": payload.on_date,
            "duration_min": payload.duration_min,
            "rpe": payload.rpe,
            "session_rpe": session_rpe(payload.rpe, payload.duration_min),
        }


@app.delete("/api/food/{log_id}")
def delete_food(log_id: int):
    """Remove one food log entry owned by the active user."""
    with SessionLocal.begin() as session:
        cur = session.execute(
            delete(FoodLog).where(FoodLog.id == log_id, FoodLog.user_id == USER_ID)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Food log not found")
        return {"deleted": log_id}


@app.delete("/api/exercise/{log_id}")
def delete_exercise(log_id: int):
    """Remove one training log entry owned by the active user."""
    with SessionLocal.begin() as session:
        cur = session.execute(
            delete(ExerciseLog).where(ExerciseLog.id == log_id, ExerciseLog.user_id == USER_ID)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Exercise log not found")
        return {"deleted": log_id}
