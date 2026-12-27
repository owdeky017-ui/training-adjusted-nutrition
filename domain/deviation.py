"""Intake deviation against load-adjusted daily nutrient targets."""

from datetime import date

from sqlalchemy import func, or_, select

from domain.dates import within_days
from models import FoodLog

TOLERANCE = 0.10
TARGET_NUTRIENTS = {"kcal": "energy", "protein_g": "protein", "carb_g": "carbohydrate"}


def _compare(intake, target_val, tolerance):
    """Return difference, percentage deviation and status for one nutrient."""
    if target_val <= 0:
        raise ValueError("Target value must be positive")

    actual = float(intake)
    goal = float(target_val)
    diff = actual - goal
    ratio = diff / goal

    if abs(ratio) <= tolerance:
        status = "on target"
    elif diff < 0:
        status = "under"
    else:
        status = "over"

    return {
        "intake": round(actual, 1),
        "target": round(goal, 1),
        "diff": round(diff, 1),
        # Distance to the exact goal is independent of the status tolerance.
        "remaining": round(max(0.0, -diff), 1),
        "pct": round(ratio * 100.0, 1),
        "status": status,
    }


def deviation(intake_kcal, protein_g, carb_g, target, tolerance=TOLERANCE):
    """Compare daily energy, protein and carbohydrate intake against targets."""
    intakes = {
        "energy_kcal": intake_kcal,
        "protein_g": protein_g,
        "carb_g": carb_g,
    }
    return {
        key: _compare(value, target[key], tolerance)
        for key, value in intakes.items()
    }


def intake_by_date(session, user_id, start, end):
    """One aggregate per recorded day. Count incomplete meals only once."""
    day = func.date(FoodLog.logged_at)
    incomplete = or_(*(getattr(FoodLog, field).is_(None) for field in TARGET_NUTRIENTS))
    stmt = select(
        day, func.sum(FoodLog.kcal), func.sum(FoodLog.protein_g), func.sum(FoodLog.carb_g),
        func.count().filter(incomplete),
    ).where(FoodLog.user_id == user_id, within_days(FoodLog.logged_at, start, end)).group_by(day)
    results = {}
    for key, kcal, protein, carbs, missing in session.execute(stmt):
        results[str(key)] = ({
            "energy_kcal": round(float(kcal or 0), 1),
            "protein_g": round(float(protein or 0), 1),
            "carb_g": round(float(carbs or 0), 1),
        }, missing)
    return results


def empty_intake():
    return {"energy_kcal": 0.0, "protein_g": 0.0, "carb_g": 0.0}, 0


def daily_intake(session, user_id, on_date):
    day = date.fromisoformat(on_date)
    return intake_by_date(session, user_id, day, day).get(day.isoformat(), empty_intake())
