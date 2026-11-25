"""Training load calculations.

Two intensity models are provided. Session-RPE needs a perceived exertion
rating and a duration, so it applies to any session. TRIMP needs heart rate,
so it applies only where heart rate was recorded.
"""

import math

TRIMP_COEF = {
    "male": (0.64, 1.92),
    "female": (0.86, 1.67),
}


def session_rpe(rpe, minutes):
    """Perceived exertion multiplied by session duration."""
    if rpe is None or minutes is None:
        return None
    return round(float(rpe) * float(minutes), 1)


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

def _window_sum(conn, user_id, on_date, days):
    """Total load over a closed window ending on on_date."""
    # days is an internal integer constant, never user input.
    row = conn.execute(
        "SELECT COALESCE(SUM(trimp), 0) FROM exercise_log "
        "WHERE user_id = ? AND date(performed_at) "
        "BETWEEN date(?, ?) AND date(?)",
        (user_id, on_date, f"-{days - 1} days", on_date),
    ).fetchone()
    return float(row[0])


def acute_load(conn, user_id, on_date, days=7):
    """Load accumulated over the last seven days, today included."""
    return round(_window_sum(conn, user_id, on_date, days), 1)


def chronic_load(conn, user_id, on_date, days=28):
    """The same window over twenty-eight days, expressed per week."""
    total = _window_sum(conn, user_id, on_date, days)
    return round(total / (days / 7), 1)


def load_ratio(acute, chronic):
    """Acute against chronic. Returns None when there is no baseline."""
    if not chronic:
        return None
    return round(acute / chronic, 2)
