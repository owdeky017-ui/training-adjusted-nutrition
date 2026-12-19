"""Intake deviation against load-adjusted daily nutrient targets."""

from datetime import date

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


def daily_intake(conn, user_id, on_date):
    """Sum resolved energy, protein and carbohydrate intake for one day."""
    date.fromisoformat(on_date)
    row = conn.execute(
        "SELECT COALESCE(SUM(kcal), 0), COALESCE(SUM(protein_g), 0), "
        "COALESCE(SUM(carb_g), 0) FROM food_log "
        "WHERE user_id = ? AND date(logged_at) = date(?)",
        (user_id, on_date),
    ).fetchone()
    return {
        "energy_kcal": round(float(row[0]), 1),
        "protein_g": round(float(row[1]), 1),
        "carb_g": round(float(row[2]), 1),
    }