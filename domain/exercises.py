"""The shared catalogue describes a session. Its load comes from the session alone."""
import json

from pydantic import TypeAdapter
from sqlalchemy import func, or_, select
from sqlalchemy.orm import load_only

from domain.heart_rate import saved_heart_rate
from domain.load import session_rpe, session_trimp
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


LIBRARY_PAGE_SIZE = 12


def _search(stmt, query):
    # Each word can occur in any of the three fields.
    for term in query.split()[:5]:
        stmt = stmt.where(or_(
            Exercise.name.icontains(term, autoescape=True),
            Exercise.equipment.icontains(term, autoescape=True),
            Exercise.primary_muscles.icontains(term, autoescape=True),
        ))
    return stmt


def find_exercises(session, query):
    stmt = _search(select(Exercise).options(EXERCISE_DETAILS), query)
    rows = session.scalars(stmt.order_by(Exercise.name, Exercise.id).limit(20))
    return [describe_exercise(item) for item in rows]


def exercise_filters(session):
    """Offer the values actually available in this installation, including small demo databases."""
    muscles, equipment, levels = set(), set(), set()
    rows = session.execute(select(Exercise.primary_muscles, Exercise.equipment, Exercise.level).distinct())
    for primary, tool, level in rows:
        if primary:
            muscles.update(json.loads(primary))
        if tool:
            equipment.add(tool)
        if level:
            levels.add(level)
    return {"muscles": sorted(muscles), "equipment": sorted(equipment), "levels": sorted(levels)}


def browse_exercises(session, query, muscle, equipment, level, page):
    """Page by name and then by ID so equal names remain distinct and stable."""
    stmt = _search(select(Exercise), query)
    if muscle:
        # Primary muscle names are JSON strings. Match the entire quoted token on SQLite and PostgreSQL.
        token = json.dumps(muscle, ensure_ascii=False)
        stmt = stmt.where(Exercise.primary_muscles.icontains(token, autoescape=True))
    for value, column in ((equipment, Exercise.equipment), (level, Exercise.level)):
        if value:
            stmt = stmt.where(func.lower(column) == value.lower())
    total = session.scalar(stmt.with_only_columns(func.count(Exercise.id)))
    rows = session.scalars(stmt.options(EXERCISE_DETAILS, load_only(Exercise.level))
                           .order_by(Exercise.name, Exercise.id)
                           .offset((page - 1) * LIBRARY_PAGE_SIZE).limit(LIBRARY_PAGE_SIZE))
    return {"items": [{**describe_exercise(row), "level": row.level} for row in rows],
            "page": page, "page_size": LIBRARY_PAGE_SIZE, "total": total}


def exercise_detail(session, exercise_id):
    # Keep instructions off list queries. Unlicensed media fields never leave the database.
    item = session.get(Exercise, exercise_id, options=[EXERCISE_DETAILS, load_only(
        Exercise.level, Exercise.category, Exercise.mechanic, Exercise.force,
        Exercise.secondary_muscles, Exercise.instructions,
    )])
    if item is None:
        return None
    return {
        **describe_exercise(item),
        "category": item.category, "level": item.level, "mechanic": item.mechanic, "force": item.force,
        "secondary_muscles": json.loads(item.secondary_muscles) if item.secondary_muscles else None,
        "instructions": json.loads(item.instructions) if item.instructions else None,
    }


def logged_session(log, exercise):
    """Return one whole session and its optional catalogue reference."""
    result = {
        "id": log.id, "performed_at": log.performed_at,
        "session_type": log.session_type, "source": log.source,
        "duration_min": log.duration_min, "rpe": log.rpe,
        "session_rpe": session_rpe(log.rpe, log.duration_min),
    }
    result["trimp"], result["trimp_reason"] = session_trimp(log)
    # Historical rows may have recorded strength values before session types existed.
    for field in SESSION_DETAILS:
        value = getattr(log, field)
        if value is not None:
            result[field] = value
    rates = saved_heart_rate(log)
    if rates:
        result["heart_rate"] = rates
    if exercise is not None:
        result.update(exercise_id=exercise.id, exercise=describe_exercise(exercise))
    return result
