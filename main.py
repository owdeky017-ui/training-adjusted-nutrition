"""FastAPI entry point and JSON API for the nutrition-load prototype."""

from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, ValidationError

from sqlalchemy import delete, func, select

from auth import CurrentAccount, lookup_account, router as auth_router
from database import SessionLocal, database_path
from models import ExerciseLog, Food, FoodLog
from domain.deviation import daily_intake, deviation
from domain.load import acute_load, chronic_load, load_ratio, session_rpe
from domain.nutrition import HIGH_RATIO, LOW_RATIO, bmr, targets
from domain.profiles import ProfileConflict, ProfileEdit, ProfileValues, load_timeline, update_profile
from domain.resolver import log_food

BASE = Path(__file__).resolve().parent
TEMPLATES = Jinja2Templates(directory=str(BASE / "templates"))
DEMO_DATE = "2026-11-28"

app = FastAPI(title="Training-Load-Driven Nutrition Prototype")


app.include_router(auth_router)


@app.middleware("http")
async def web_policy(request: Request, call_next):
    # This application serves the web UI and API on the same origin. Only our
    # same-origin scripts can set this header without a CORS preflight.
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        expected = f"{request.url.scheme}://{request.url.netloc}"
        if (request.headers.get("X-Requested-With") != "XMLHttpRequest"
                or (origin is not None and origin != expected)
                or request.headers.get("sec-fetch-site") == "cross-site"):
            return JSONResponse({"detail": "Same-origin request required."}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # FastAPI validation details can include the original request body.
    if request.url.path == "/api/profile":
        return JSONResponse({"detail": "Check your profile values and try again."}, status_code=422)
    if request.url.path.startswith("/api/auth/"):
        detail = "Check your email and password."
        if request.url.path.endswith("/register"):
            detail = "Enter a valid email and a passphrase of 15 to 128 characters."
        elif request.url.path.endswith("/setup"):
            detail = "Check your profile values and try again."
        return JSONResponse({"detail": detail}, status_code=422)
    return await request_validation_exception_handler(request, exc)


def default_date():
    return DEMO_DATE if database_path().name == "demo.db" else date.today().isoformat()


class FoodInput(BaseModel):
    """Payload for logging one free-text food entry."""

    raw_text: str = Field(..., min_length=1, max_length=120)
    on_date: str = Field(default_factory=default_date)


class ExerciseInput(BaseModel):
    """Payload for logging one session-RPE workout."""

    duration_min: float = Field(..., gt=0, le=600)
    rpe: float = Field(..., ge=1, le=10)
    on_date: str = Field(default_factory=default_date)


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


def _require_profile(timeline):
    if timeline is None:
        raise HTTPException(404, "Profile not found")
    return timeline


def _day_snapshot(session, user_id, profile, day_str):
    """Use the measurement values in effect for this specific day."""
    resting = bmr(profile["weight_kg"], profile["height_cm"], profile["age"], profile["sex"])
    acute = acute_load(session, user_id, day_str, metric="session_rpe")
    chronic = chronic_load(session, user_id, day_str, metric="session_rpe")
    ratio = load_ratio(acute, chronic)

    fixed_t = targets(profile["weight_kg"], resting, profile["activity_factor"], None)
    dyn_t = targets(profile["weight_kg"], resting, profile["activity_factor"], ratio)

    intake, missing = daily_intake(session, user_id, day_str)
    fixed_dev = deviation(intake["energy_kcal"], intake["protein_g"], intake["carb_g"], fixed_t)
    dyn_dev = deviation(intake["energy_kcal"], intake["protein_g"], intake["carb_g"], dyn_t)

    false_green = (
        missing == 0
        and fixed_dev["protein_g"]["status"] != "under"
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
        "incomplete_food_count": missing,
        "deviation": dyn_dev,
        "fixed_deviation": fixed_dev,
        "false_green": false_green,
    }


@app.get("/login", response_class=HTMLResponse)
@app.get("/register", response_class=HTMLResponse)
def account_page(request: Request):
    if lookup_account(request):
        return RedirectResponse("/", status_code=303)
    return TEMPLATES.TemplateResponse(
        request, "account.html", {"mode": request.url.path.lstrip("/"), "account": None}
    )


@app.get("/", response_class=HTMLResponse)
def index(request: Request, on_date: str | None = None):
    account = lookup_account(request)
    if not account:
        return RedirectResponse("/login", status_code=303)
    if not account.profile_ready:
        return TEMPLATES.TemplateResponse(request, "account.html", {"mode": "setup", "account": account})
    day = default_date() if on_date is None else on_date
    _parse_date(day)
    return TEMPLATES.TemplateResponse(
        request, "index.html",
        {"default_date": day, "account": account, "demo": database_path().name == "demo.db"},
    )


@app.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request):
    account = lookup_account(request)
    if not account:
        return RedirectResponse("/login", status_code=303)
    if not account.profile_ready:
        return RedirectResponse("/", status_code=303)
    return TEMPLATES.TemplateResponse(
        request, "profile.html", {"account": account, "demo": database_path().name == "demo.db"}
    )


@app.get("/api/profile", tags=["Profile"])
def get_profile(account: CurrentAccount):
    with SessionLocal() as db:
        return _require_profile(load_timeline(db, account.id)).as_dict(default_date())


@app.put("/api/profile", tags=["Profile"])
def edit_profile(payload: ProfileEdit, account: CurrentAccount):
    today = default_date()
    try:
        with SessionLocal.begin() as db:
            timeline = _require_profile(update_profile(db, account.id, payload, today))
            return timeline.as_dict(today)
    except ProfileConflict as exc:
        raise HTTPException(409, "Profile changed. Reload this page before saving again.") from exc


@app.get("/api/summary")
def summary(account: CurrentAccount, on_date: str | None = None, days: int = 28):
    """Return daily summary, logs and multi-day trend series."""
    user_id = account.id
    if on_date is None:
        on_date = default_date()
    end_day = _parse_date(on_date)
    on_date = end_day.isoformat()
    span = max(7, min(days, 60))

    start_day = end_day - timedelta(days=span - 1)
    with SessionLocal() as session:
        timeline = _require_profile(load_timeline(session, user_id, start_day.isoformat()))
        try:
            ProfileValues.model_validate(timeline.current)
        except ValidationError as exc:
            raise HTTPException(409, "Complete your profile before calculating targets.") from exc
        profile = timeline.on(on_date)
        today = _day_snapshot(session, user_id, profile, on_date)

        food_query = (
            select(FoodLog.id, FoodLog.logged_at, FoodLog.raw_text, Food.name,
                   FoodLog.quantity_g, FoodLog.kcal, FoodLog.protein_g, FoodLog.carb_g,
                   FoodLog.confidence, FoodLog.method)
            .outerjoin(Food)
            .where(FoodLog.user_id == user_id, func.date(FoodLog.logged_at) == end_day.isoformat())
            .order_by(FoodLog.logged_at.desc(), FoodLog.id.desc())
        )
        food_rows = session.execute(food_query).mappings().all()

        exercise_query = (
            select(ExerciseLog.id, ExerciseLog.performed_at, ExerciseLog.duration_min, ExerciseLog.rpe)
            .where(ExerciseLog.user_id == user_id, func.date(ExerciseLog.performed_at) == end_day.isoformat())
            .order_by(ExerciseLog.performed_at.desc(), ExerciseLog.id.desc())
        )
        ex_rows = session.execute(exercise_query).mappings()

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

        series = []
        for offset in range(span):
            d_str = (start_day + timedelta(days=offset)).isoformat()
            snap = today if d_str == on_date else _day_snapshot(
                session, user_id, timeline.on(d_str), d_str
            )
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
                    "carb_fixed": snap["fixed_targets"]["carb_g"],
                    "energy_intake": snap["intake"]["energy_kcal"],
                    "energy_dynamic": snap["dynamic_targets"]["energy_kcal"],
                    "energy_fixed": snap["fixed_targets"]["energy_kcal"],
                    "incomplete_food_count": snap["incomplete_food_count"],
                    "false_green": snap["false_green"],
                }
            )

        food_count = session.scalar(select(func.count()).select_from(Food))

        return {
            "profile": profile,
            "today": today,
            "food_logs": [dict(r) for r in food_rows],
            "exercise_logs": exercise_logs,
            "series": series,
            "food_count": food_count,
        }


@app.post("/api/food")
def add_food(payload: FoodInput, account: CurrentAccount):
    """Resolve and store a free-text food entry."""
    _parse_date(payload.on_date)
    with SessionLocal.begin() as session:
        result = log_food(session, account.id, payload.raw_text.strip(), f"{payload.on_date}T12:00:00")
        return result


@app.post("/api/exercise")
def add_exercise(payload: ExerciseInput, account: CurrentAccount):
    """Store a session-RPE training session."""
    _parse_date(payload.on_date)
    with SessionLocal.begin() as session:
        session.add(ExerciseLog(
            user_id=account.id, performed_at=f"{payload.on_date}T18:00:00",
            duration_min=payload.duration_min, rpe=payload.rpe,
        ))
        return {
            "on_date": payload.on_date,
            "duration_min": payload.duration_min,
            "rpe": payload.rpe,
            "session_rpe": session_rpe(payload.rpe, payload.duration_min),
        }


@app.delete("/api/food/{log_id}")
def delete_food(log_id: int, account: CurrentAccount):
    """Remove one food log entry owned by the active user."""
    with SessionLocal.begin() as session:
        cur = session.execute(
            delete(FoodLog).where(FoodLog.id == log_id, FoodLog.user_id == account.id)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Food log not found")
        return {"deleted": log_id}


@app.delete("/api/exercise/{log_id}")
def delete_exercise(log_id: int, account: CurrentAccount):
    """Remove one training log entry owned by the active user."""
    with SessionLocal.begin() as session:
        cur = session.execute(
            delete(ExerciseLog).where(ExerciseLog.id == log_id, ExerciseLog.user_id == account.id)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Exercise log not found")
        return {"deleted": log_id}
