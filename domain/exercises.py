"""The shared catalogue describes a session. Its load comes from the session alone."""
import json

from sqlalchemy import or_, select

from domain.load import session_rpe
from models import Exercise


def describe_exercise(item):
    # The current SQLite and PostgreSQL models store muscle names as JSON text.
    try:
        muscles = json.loads(item.primary_muscles or "[]")
    except json.JSONDecodeError:
        muscles = []
    return {
        "id": item.id,
        "name": item.name,
        "equipment": item.equipment,
        "primary_muscles": [m for m in muscles if isinstance(m, str)] if isinstance(muscles, list) else [],
        "met": item.met,
    }


def find_exercises(session, query):
    term = query.strip()
    stmt = select(Exercise)
    if term:
        stmt = stmt.where(or_(
            Exercise.name.icontains(term, autoescape=True),
            Exercise.equipment.icontains(term, autoescape=True),
            Exercise.primary_muscles.icontains(term, autoescape=True),
        ))
    rows = session.scalars(stmt.order_by(Exercise.name, Exercise.id).limit(20))
    return [describe_exercise(item) for item in rows]


def logged_session(log, exercise):
    """Preserve the original response shape for unlinked and historical records."""
    result = {
        "id": log.id, "performed_at": log.performed_at,
        "duration_min": log.duration_min, "rpe": log.rpe,
        "session_rpe": session_rpe(log.rpe, log.duration_min),
    }
    if exercise is not None:
        result.update(exercise_id=exercise.id, exercise=describe_exercise(exercise))
    return result
