"""Intake deviation against load-adjusted daily nutrient targets."""

from datetime import date

from sqlalchemy import func, select

from models import FoodLog

TOLERANCE = 0.10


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


def daily_intake(session, user_id, on_date):
    """Sum recorded values for one user and day."""
    day = date.fromisoformat(on_date)
    stmt = select(
        func.sum(FoodLog.kcal), func.sum(FoodLog.protein_g), func.sum(FoodLog.carb_g)
    ).where(FoodLog.user_id == user_id, func.date(FoodLog.logged_at) == day.isoformat())
    row = session.execute(stmt).one()
    return {
        "energy_kcal": round(float(row[0] or 0), 1),
        "protein_g": round(float(row[1] or 0), 1),
        "carb_g": round(float(row[2] or 0), 1),
    }