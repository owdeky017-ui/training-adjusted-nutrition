"""FastAPI entry point and JSON API for the nutrition-load prototype."""

from datetime import date, timedelta
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from domain.deviation import daily_intake, deviation
from domain.load import acute_load, chronic_load, load_ratio, session_rpe
from domain.nutrition import HIGH_RATIO, LOW_RATIO, bmr, targets
from domain.resolver import log_food

BASE = Path(__file__).resolve().parent
DB = BASE / "data" / "fyp.db"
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


def _connect():
    """Open a SQLite connection with foreign keys enabled."""
    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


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


def _get_profile(conn):
    """Fetch the active user's physical profile."""
    row = conn.execute(
        "SELECT weight_kg, height_cm, age, sex, activity_factor "
        "FROM profiles WHERE user_id = ?",
        (USER_ID,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return dict(row)


def _day_snapshot(conn, profile, resting, day_str):
    """Compute load, dynamic targets, fixed targets and deviations for one day."""
    acute = acute_load(conn, USER_ID, day_str, metric="session_rpe")
    chronic = chronic_load(conn, USER_ID, day_str, metric="session_rpe")
    ratio = load_ratio(acute, chronic)

    fixed_t = targets(profile["weight_kg"], resting, profile["activity_factor"], None)
    dyn_t = targets(profile["weight_kg"], resting, profile["activity_factor"], ratio)

    intake = daily_intake(conn, USER_ID, day_str)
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

    conn = _connect()
    try:
        profile = _get_profile(conn)
        resting = bmr(profile["weight_kg"], profile["height_cm"], profile["age"], profile["sex"])
        today = _day_snapshot(conn, profile, resting, on_date)

        food_rows = conn.execute(
            "SELECT fl.id, fl.logged_at, fl.raw_text, f.name, fl.quantity_g, "
            "fl.kcal, fl.protein_g, fl.carb_g, fl.confidence, fl.method "
            "FROM food_log fl LEFT JOIN foods f ON f.id = fl.food_id "
            "WHERE fl.user_id = ? AND date(fl.logged_at) = date(?) "
            "ORDER BY fl.logged_at DESC, fl.id DESC",
            (USER_ID, on_date),
        ).fetchall()

        today["incomplete_food_count"] = sum(
            any(row[key] is None for key in ("kcal", "protein_g", "carb_g"))
            for row in food_rows
        )

        ex_rows = conn.execute(
            "SELECT id, performed_at, duration_min, rpe "
            "FROM exercise_log "
            "WHERE user_id = ? AND date(performed_at) = date(?) "
            "ORDER BY performed_at DESC, id DESC",
            (USER_ID, on_date),
        ).fetchall()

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
            snap = _day_snapshot(conn, profile, resting, d_str)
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
        
        food_count = conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0]

        return {
            "profile": profile,
            "today": today,
            "food_logs": [dict(r) for r in food_rows],
            "exercise_logs": exercise_logs,
            "series": series,
            "food_count": food_count,
        }
    finally:
        conn.close()


@app.post("/api/food")
def add_food(payload: FoodInput):
    """Resolve and store a free-text food entry."""
    _parse_date(payload.on_date)
    conn = _connect()
    try:
        result = log_food(conn, USER_ID, payload.raw_text.strip(), f"{payload.on_date}T12:00:00")
        return result
    finally:
        conn.close()


@app.post("/api/exercise")
def add_exercise(payload: ExerciseInput):
    """Store a session-RPE training session."""
    _parse_date(payload.on_date)
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO exercise_log (user_id, performed_at, duration_min, rpe) "
            "VALUES (?, ?, ?, ?)",
            (USER_ID, f"{payload.on_date}T18:00:00", payload.duration_min, payload.rpe),
        )
        conn.commit()
        return {
            "on_date": payload.on_date,
            "duration_min": payload.duration_min,
            "rpe": payload.rpe,
            "session_rpe": session_rpe(payload.rpe, payload.duration_min),
        }
    finally:
        conn.close()


@app.delete("/api/food/{log_id}")
def delete_food(log_id: int):
    """Remove one food log entry owned by the active user."""
    conn = _connect()
    try:
        cur = conn.execute(
            "DELETE FROM food_log WHERE id = ? AND user_id = ?",
            (log_id, USER_ID),
        )
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Food log not found")
        return {"deleted": log_id}
    finally:
        conn.close()


@app.delete("/api/exercise/{log_id}")
def delete_exercise(log_id: int):
    """Remove one training log entry owned by the active user."""
    conn = _connect()
    try:
        cur = conn.execute(
            "DELETE FROM exercise_log WHERE id = ? AND user_id = ?",
            (log_id, USER_ID),
        )
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Exercise log not found")
        return {"deleted": log_id}
    finally:
        conn.close()
