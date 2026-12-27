"""The shared catalogue describes a session. Its load comes from the session alone."""
import json

from pydantic import TypeAdapter
from sqlalchemy import or_, select
from sqlalchemy.orm import load_only

from domain.load import session_rpe
from models import Exercise

FREE_EXERCISE_PREFIX = "free-exercise-db:"
SESSION_DETAILS = ("sets", "reps", "weight_kg", "volume_load", "distance_km", "workout_kcal")

EXERCISE_DETAILS = load_only(
    Exercise.id, Exercise.source_id, Exercise.name, Exercise.equipment, Exercise.primary_muscles, Exercise.met
)


def validate_muscle_lists(values):
    """Check JSON at catalogue creation so reads only need to decode it."""
    muscles = TypeAdapter(list[str])
    for value in values:
        if value is not None:
            muscles.validate_json(value, strict=True)


def describe_exercise(item):
    details = {
        "id": item.id,
        "name": item.name,
        "equipment": item.equipment,
        "primary_muscles": json.loads(item.primary_muscles) if item.primary_muscles else [],
        "met": item.met,
    }
    if item.source_id.startswith(FREE_EXERCISE_PREFIX):
        details["catalogue"] = "Free Exercise DB"
    return details


def find_exercises(session, query):
    stmt = select(Exercise).options(EXERCISE_DETAILS)
    # Each WHERE adds an AND. A word can occur in any of the three fields.
    for term in query.split()[:5]:
        stmt = stmt.where(or_(
            Exercise.name.icontains(term, autoescape=True),
            Exercise.equipment.icontains(term, autoescape=True),
            Exercise.primary_muscles.icontains(term, autoescape=True),
        ))
    rows = session.scalars(stmt.order_by(Exercise.name, Exercise.id).limit(20))
    return [describe_exercise(item) for item in rows]


def logged_session(log, exercise):
    """Return one whole session and its optional catalogue reference."""
    result = {
        "id": log.id, "performed_at": log.performed_at,
        "session_type": log.session_type, "source": log.source,
        "duration_min": log.duration_min, "rpe": log.rpe,
        "session_rpe": session_rpe(log.rpe, log.duration_min),
    }
    # Historical rows may have recorded strength values before session types existed.
    for field in SESSION_DETAILS:
        value = getattr(log, field)
        if value is not None:
            result[field] = value
    if exercise is not None:
        result.update(exercise_id=exercise.id, exercise=describe_exercise(exercise))
    return result
