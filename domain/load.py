"""Training load calculations.

Two intensity models are provided. Session-RPE needs a perceived exertion
rating and a duration, so it applies to any session. TRIMP needs heart rate,
so it applies only where heart rate was recorded.
"""

import math
from datetime import date, timedelta

from sqlalchemy import func, select

from domain.dates import within_days

from models import ExerciseLog

TRIMP_COEF = {
    "male": (0.64, 1.92),
    "female": (0.86, 1.67),
}


def session_rpe(rpe, minutes):
    """Perceived exertion multiplied by session duration."""
    if rpe is None or minutes is None:
        return None
    return round(float(rpe) * float(minutes), 1)


def strength_volume(sets, reps, weight_kg):
    """Total external weight for uniform sets of one exercise, in kilograms."""
    if None in (sets, reps, weight_kg):
        return None
    return round(sets * reps * weight_kg, 2)


def tanaka_hr_max(age):
    """Age-predicted maximum heart rate."""
    return round(208.0 - 0.7 * float(age), 1)


def trimp(minutes, hr_avg, hr_rest, hr_max, sex="male"):
    """Heart-rate weighted session duration."""
    if None in (minutes, hr_avg, hr_rest, hr_max):
        return None
    if hr_max <= hr_rest:
        raise ValueError("hr_max must exceed hr_rest")

    ratio = (float(hr_avg) - float(hr_rest)) / (float(hr_max) - float(hr_rest))
    ratio = max(0.0, min(ratio, 1.0))

    a, b = TRIMP_COEF.get(sex, TRIMP_COEF["male"])
    return round(float(minutes) * ratio * a * math.exp(b * ratio), 1)


# The web form records duration and perceived effort. Heart-rate load is opt-in.
DEFAULT_METRIC = "session_rpe"
LOAD_EXPR = {
    "trimp": ExerciseLog.trimp,
    "session_rpe": ExerciseLog.rpe * ExerciseLog.duration_min,
}


def _window_sum(session, user_id, on_date, days, metric=DEFAULT_METRIC):
    """Sum a closed interval with exactly days calendar dates."""
    end = date.fromisoformat(on_date)
    if metric not in LOAD_EXPR:
        raise ValueError(f"Unsupported load metric: {metric}")

    start = end - timedelta(days=days - 1)
    stmt = select(func.sum(LOAD_EXPR[metric])).where(
        ExerciseLog.user_id == user_id,
        within_days(ExerciseLog.performed_at, start, end),
    )
    return float(session.scalar(stmt) or 0)


def acute_load(session, user_id, on_date, days=7, metric=DEFAULT_METRIC):
    """Load accumulated over the last seven days, today included."""
    return round(_window_sum(session, user_id, on_date, days, metric=metric), 1)


def chronic_load(session, user_id, on_date, days=28, metric=DEFAULT_METRIC):
    """The same window over twenty-eight days, expressed per week."""
    total = _window_sum(session, user_id, on_date, days, metric=metric)
    return round(total / (days / 7), 1)


def session_windows(session, user_id, start, end):
    """Include the 27 preceding days even for the first visible chart point."""
    first = start - timedelta(days=27)
    day = func.date(ExerciseLog.performed_at)
    stmt = select(day, func.sum(LOAD_EXPR["session_rpe"])).where(
        ExerciseLog.user_id == user_id, within_days(ExerciseLog.performed_at, first, end)
    ).group_by(day)
    daily = {str(key): float(total or 0) for key, total in session.execute(stmt)}
    # Sum unrounded daily values across fixed calendar windows, including rest days.
    history = []
    windows = {}
    for index in range((end - first).days + 1):
        key = (first + timedelta(days=index)).isoformat()
        history.append(daily.get(key, 0.0))
        if index >= 27:
            windows[key] = round(sum(history[-7:]), 1), round(sum(history[-28:]) / 4, 1)
    return windows


def load_ratio(acute, chronic):
    """Acute against chronic. Returns None when there is no baseline."""
    if not chronic:
        return None
    return round(acute / chronic, 2)
