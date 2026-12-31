"""Training load calculations.

Two intensity models are provided. Session-RPE needs a perceived exertion
rating and a duration, so it applies to any session. TRIMP needs heart rate,
so it applies only where heart rate was recorded.
"""

import math
from collections import defaultdict
from dataclasses import dataclass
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


def trimp(minutes, hr_avg, hr_rest, hr_max, sex=None):
    """Banister TRIMP in AU. No score without the original coefficient set."""
    if sex is not None and sex not in TRIMP_COEF:
        raise ValueError("Unknown TRIMP coefficient set")
    if None in (minutes, hr_avg, hr_rest, hr_max):
        return None
    if not math.isfinite(minutes) or minutes <= 0:
        raise ValueError("Duration must be positive and finite")
    if not all(math.isfinite(hr) and 1 <= hr <= 300 for hr in (hr_avg, hr_rest, hr_max)):
        raise ValueError("Invalid heart rate")
    if hr_max <= hr_rest:
        raise ValueError("hr_max must exceed hr_rest")
    if not hr_rest <= hr_avg <= hr_max:
        raise ValueError("Average heart rate must be between resting and maximum")
    if sex is None:
        return None

    ratio = (hr_avg - hr_rest) / (hr_max - hr_rest)
    a, b = TRIMP_COEF[sex]
    return round(minutes * ratio * a * math.exp(b * ratio), 1)


def session_trimp(log):
    """Use only the immutable session inputs, including for pre-3.3 rows."""
    inputs = (log.duration_min, log.hr_avg, log.hr_rest, log.hr_max, log.hr_sex)
    labels = ("duration", "average HR", "resting HR", "maximum HR", "profile sex")
    missing = [label for label, value in zip(labels, inputs) if value is None]
    if missing:
        return None, "Missing " + ", ".join(missing) + "."
    try:
        # Never trust a legacy numeric score without its original inputs.
        return trimp(*inputs), None
    except (ValueError, TypeError):
        return None, "Invalid duration, heart rates or profile sex in this session."


DEFAULT_METRIC = "session_rpe"


@dataclass
class _Day:
    rpe: float = 0.0
    tenths: int = 0
    covered: int = 0
    total: int = 0


def _training_days(session, user_id, start, end):
    """One bounded projection for both metrics. Older snapshots may lack a stored score."""
    log = ExerciseLog
    stmt = select(
        log.performed_at, log.duration_min, log.rpe, log.hr_avg, log.hr_rest, log.hr_max, log.hr_sex
    ).where(log.user_id == user_id, within_days(log.performed_at, start, end))
    daily = defaultdict(_Day)
    for row in session.execute(stmt):
        day = daily[row.performed_at[:10]]
        day.total += 1
        if row.duration_min is not None and row.rpe is not None:
            day.rpe += row.duration_min * row.rpe
        score, _ = session_trimp(row)
        if score is not None:
            day.covered += 1
            day.tenths += round(score * 10)
    return daily


def _trimp_total(days):
    """No sessions means zero. Any unscored session makes this window incomplete."""
    covered = sum(day.covered for day in days)
    total = sum(day.total for day in days)
    value = sum(day.tenths for day in days) / 10 if covered == total else None
    return value, {"covered": covered, "total": total}


def _window_sum(session, user_id, on_date, days, metric=DEFAULT_METRIC):
    """Sum a closed interval with exactly days calendar dates."""
    end = date.fromisoformat(on_date)
    start = end - timedelta(days=days - 1)
    if metric == "trimp":
        rows = _training_days(session, user_id, start, end)
        return _trimp_total(rows.values())[0]
    if metric != DEFAULT_METRIC:
        raise ValueError(f"Unsupported load metric: {metric}")
    stmt = select(func.sum(ExerciseLog.rpe * ExerciseLog.duration_min)).where(
        ExerciseLog.user_id == user_id, within_days(ExerciseLog.performed_at, start, end),
    )
    return float(session.scalar(stmt) or 0)


def acute_load(session, user_id, on_date, days=7, metric=DEFAULT_METRIC):
    """Load accumulated over the last seven days, today included."""
    total = _window_sum(session, user_id, on_date, days, metric=metric)
    return None if total is None else round(total, 1)


def chronic_load(session, user_id, on_date, days=28, metric=DEFAULT_METRIC):
    """The same window over twenty-eight days, expressed per week."""
    total = _window_sum(session, user_id, on_date, days, metric=metric)
    return None if total is None else round(total / (days / 7), 1)


def session_windows(session, user_id, start, end):
    """Include the 27 preceding days even for the first visible chart point."""
    first = start - timedelta(days=27)
    daily = _training_days(session, user_id, first, end)
    history = []
    windows = {}
    for index in range((end - first).days + 1):
        key = (first + timedelta(days=index)).isoformat()
        history.append(daily[key])
        if index < 27:
            continue
        week, month = history[-7:], history[-28:]
        # Keep the original unrounded session-RPE arithmetic for nutrition.
        rpe = round(sum(d.rpe for d in week), 1), round(sum(d.rpe for d in month) / 4, 1)
        today, day_count = _trimp_total(history[-1:])
        acute, week_count = _trimp_total(week)
        total, month_count = _trimp_total(month)
        chronic = None if total is None else round(total / 4, 1)
        windows[key] = rpe, {
            "daily": today, "acute": acute, "chronic": chronic,
            "ratio": load_ratio(acute, chronic),
            "coverage": {"day": day_count, "7d": week_count, "28d": month_count},
        }
    return windows


def load_ratio(acute, chronic):
    """Return no ratio for an incomplete window or a zero baseline."""
    if acute is None or not chronic:
        return None
    return round(acute / chronic, 2)
