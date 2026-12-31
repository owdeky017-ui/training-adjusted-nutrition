"""FastAPI entry point and JSON API for the nutrition-load prototype."""

from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Path as PathParam, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from sqlalchemy import delete, func, select

from auth import CurrentAccount, lookup_account, router as auth_router
from database import SessionLocal, database_path, postgres_engine
from log_csv import router as csv_router
from models import Exercise, ExerciseLog, Food, FoodLog
from domain.exercises import (
    EXERCISE_DETAILS, browse_exercises, exercise_detail, exercise_filters, find_exercises, logged_session,
)
from domain.dates import within_days
from domain.deviation import deviation, empty_intake, intake_by_date
from domain.heart_rate import HeartRateInput, ProfileAgeChanged
from domain.load import load_ratio, session_trimp, session_windows, strength_volume
from domain.nutrition import HIGH_RATIO, LOW_RATIO, bmr, targets
from domain.profiles import ProfileConflict, ProfileEdit, is_valid_profile, load_timeline, update_profile
from domain.resolver import MAX_GRAMS, MIN_GRAMS, ConfirmFood, food_result, log_food, preview

BASE = Path(__file__).resolve().parent
TEMPLATES = Jinja2Templates(directory=str(BASE / "templates"))
DEMO_DATE = "2026-11-28"

app = FastAPI(title="Training-Load-Driven Nutrition Prototype")


def postgres_app():
    """Opt into a prepared local PostgreSQL database in a dedicated server process."""
    engine = postgres_engine()
    with engine.connect() as conn:
        conn.execute(select(Food.id).limit(1))
    SessionLocal.configure(bind=engine)
    return app


app.include_router(auth_router)
app.include_router(csv_router)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
web_build = BASE / "frontend" / "dist"
REACT_READY = (web_build / "index.html").is_file()
if REACT_READY:
    app.mount("/ui", StaticFiles(directory=web_build, html=True), name="ui")


@app.middleware("http")
async def web_policy(request: Request, call_next):
    # Writes require X-Requested-With, which triggers preflight across origins.
    # Check Origin when supplied and reject Sec-Fetch-Site: cross-site even
    # when the browser omits Origin.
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
    # Only expose recognised field names. Validation inputs, messages and
    # context can include credentials, pasted CSV data or unexpected keys.
    labels = {
        "email": "email address", "password": "passphrase (15 to 128 characters)",
        "age": "age", "sex": "sex", "height_cm": "height", "weight_kg": "weight",
        "activity_factor": "activity level", "version": "profile version",
        "csv_text": "CSV text (up to 250,000 characters)", "start": "start date",
        "end": "end date", "raw_text": "food description", "quantity_g": "grams",
        "food_id": "food selection", "portion_id": "portion selection",
        "exercise_id": "exercise selection", "q": "search text",
        "muscle": "primary muscle", "equipment": "equipment", "level": "difficulty", "page": "page",
        "session_type": "session type", "sets": "sets", "reps": "reps per set",
        "heart_rate": "heart rate (1–300 bpm in steps of 0.1)", "estimate_for_age": "estimate age (18–81)",
        "distance_km": "distance in km", "workout_kcal": "workout energy in kcal",
        "duration_min": "minutes", "rpe": "RPE", "on_date": "date", "days": "days",
    }
    fields = sorted({key for error in exc.errors() for key in error["loc"] if key in labels})
    names = ", ".join(labels[key] for key in fields) or "the submitted values"
    return JSONResponse({"detail": f"Check {names} and try again.", "fields": fields}, status_code=422)


def default_date():
    return DEMO_DATE if database_path().name == "demo.db" else date.today().isoformat()


@app.get("/api/context")
def context(request: Request):
    return {"account": lookup_account(request), "default_date": default_date(),
            "demo": database_path().name == "demo.db"}


class FoodInput(BaseModel):
    """Payload for logging one free-text food entry."""

    model_config = ConfigDict(str_strip_whitespace=True)
    raw_text: str = Field(..., min_length=1, max_length=120)
    on_date: str = Field(default_factory=default_date)


class FoodSelection(FoodInput):
    portion_id: int | None = Field(default=None, gt=0, le=2_147_483_647, strict=True)
    food_id: int | None = Field(default=None, gt=0, le=2_147_483_647, strict=True)
    quantity_g: float | None = Field(default=None, ge=MIN_GRAMS, le=MAX_GRAMS)
    unresolved: bool = False

    @model_validator(mode="after")
    def check_selection(self):
        if self.portion_id is not None and self.food_id is None:
            raise ValueError("Select the food for this portion.")
        if (self.food_id is None) != (self.quantity_g is None) or (self.food_id is not None and self.unresolved):
            raise ValueError("Confirm both the food and its weight, or keep it unresolved.")
        return self


class ExerciseInput(BaseModel):
    """One session can optionally reference a shared catalogue exercise."""

    model_config = ConfigDict(extra="forbid")
    session_type: Literal["general", "strength", "running", "cycling", "basketball", "other"] = "general"
    exercise_id: int | None = Field(default=None, gt=0, le=2_147_483_647, strict=True)

    duration_min: float = Field(..., gt=0, le=600)
    rpe: float = Field(..., ge=1, le=10)
    on_date: str = Field(default_factory=default_date)
    sets: int | None = Field(default=None, strict=True, ge=1, le=100)
    reps: int | None = Field(default=None, strict=True, ge=1, le=1000)
    weight_kg: float | None = Field(default=None, strict=True, ge=0, le=2000, multiple_of=0.01)
    distance_km: float | None = Field(default=None, strict=True, ge=0.001, le=1000, multiple_of=0.001)
    heart_rate: HeartRateInput | None = None
    workout_kcal: int | None = Field(default=None, strict=True, ge=0, le=20000)

    @field_validator("sets", "reps", "weight_kg", "distance_km")
    @classmethod
    def check_activity_field(cls, value, info: ValidationInfo):
        # session_type is validated first. Keep 422 errors attached to the offending field.
        kind = info.data.get("session_type")
        if value is not None and kind is not None:
            allowed = ("running", "cycling") if info.field_name == "distance_km" else ("strength",)
            if kind not in allowed:
                raise ValueError("Field incompatible with session type.")
        return value


def _parse_date(value):
    """Parse an ISO date, including YYYY-MM-DD and YYYYMMDD, into a date object."""
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Enter a valid ISO date such as YYYY-MM-DD or YYYYMMDD.") from exc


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


def _day_snapshot(profile, day_str, loads, meals):
    """Use the measurement values in effect for this specific day."""
    resting = bmr(profile["weight_kg"], profile["height_cm"], profile["age"], profile["sex"])
    (acute, chronic), heart = loads[day_str]
    heart_phase = "incomplete" if heart["chronic"] is None else _load_phase(heart["ratio"])
    ratio = load_ratio(acute, chronic)

    fixed_t = targets(profile["weight_kg"], resting, profile["activity_factor"], None)
    dyn_t = targets(profile["weight_kg"], resting, profile["activity_factor"], ratio)

    intake, missing = meals.get(day_str, empty_intake())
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
        "trimp": {**heart, "phase": heart_phase},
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
def home(request: Request, on_date: str | None = None):
    if REACT_READY:
        query = f"?on_date={_parse_date(on_date).isoformat()}" if on_date else ""
        return RedirectResponse("/ui/" + query, status_code=303)
    return index(request, on_date)


@app.get("/legacy", response_class=HTMLResponse)
def index(request: Request, on_date: str | None = None):
    account = lookup_account(request)
    if not account:
        return RedirectResponse("/login", status_code=303)
    if not account.profile_ready:
        return TEMPLATES.TemplateResponse(request, "account.html", {"mode": "setup", "account": account})
    day = default_date() if on_date is None else _parse_date(on_date).isoformat()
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
        return RedirectResponse("/legacy", status_code=303)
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

    if end_day.toordinal() < span + 27:
        raise HTTPException(400, "Choose a date with sufficient calendar history.")
    start_day = end_day - timedelta(days=span - 1)
    with SessionLocal() as session:
        timeline = _require_profile(load_timeline(session, user_id, start_day.isoformat()))
        if not is_valid_profile(timeline.current):
            raise HTTPException(409, "Complete your profile before calculating targets.")
        profile = timeline.on(on_date)
        loads = session_windows(session, user_id, start_day, end_day)
        meals = intake_by_date(session, user_id, start_day, end_day)
        today = _day_snapshot(profile, on_date, loads, meals)

        food_query = (
            select(FoodLog.id, FoodLog.logged_at, FoodLog.raw_text, Food.name,
                   FoodLog.quantity_g, FoodLog.kcal, FoodLog.protein_g, FoodLog.carb_g,
                   FoodLog.fat_g, FoodLog.portion_source, FoodLog.portion_reference, FoodLog.method)
            .outerjoin(Food)
            .where(FoodLog.user_id == user_id, within_days(FoodLog.logged_at, end_day, end_day))
            .order_by(FoodLog.logged_at.desc(), FoodLog.id.desc())
        )
        food_rows = session.execute(food_query).mappings().all()

        exercise_query = (
            select(ExerciseLog, Exercise)
            .options(EXERCISE_DETAILS)
            .outerjoin(Exercise, ExerciseLog.exercise_id == Exercise.id)
            .where(ExerciseLog.user_id == user_id, within_days(ExerciseLog.performed_at, end_day, end_day))
            .order_by(ExerciseLog.performed_at.desc(), ExerciseLog.id.desc())
        )
        exercise_rows = session.execute(exercise_query).all()

        series = []
        for offset in range(span):
            d_str = (start_day + timedelta(days=offset)).isoformat()
            snap = today if d_str == on_date else _day_snapshot(
                timeline.on(d_str), d_str, loads, meals
            )
            series.append(
                {
                    "date": d_str,
                    "ratio": snap["load"]["ratio"],
                    "trimp": snap["trimp"],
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
            "food_logs": [food_result(r) for r in food_rows],
            "exercise_logs": [logged_session(log, item) for log, item in exercise_rows],
            "series": series,
            "food_count": food_count,
        }


@app.post("/api/food/preview")
def preview_food(payload: FoodInput, account: CurrentAccount):
    _parse_date(payload.on_date)
    with SessionLocal() as db:
        return preview(db, payload.raw_text)


@app.post("/api/food")
def add_food(payload: FoodSelection, account: CurrentAccount):
    """Revalidate a selection and calculate nutrition on the server."""
    day = _parse_date(payload.on_date).isoformat()
    try:
        with SessionLocal.begin() as session:
            return log_food(session, account.id, payload.raw_text, f"{day}T12:00:00",
                            food_id=payload.food_id, quantity_g=payload.quantity_g, portion_id=payload.portion_id,
                            unresolved=payload.unresolved)
    except ConfirmFood as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/exercises")
def exercise_library(account: CurrentAccount, q: str = Query(default="", max_length=100)):
    """Search the shared catalogue without exposing any training records."""
    with SessionLocal() as session:
        return find_exercises(session, q)


@app.get("/api/exercises/filters")
def library_filters(account: CurrentAccount):
    with SessionLocal() as session:
        return exercise_filters(session)


@app.get("/api/exercises/library")
def library_page(account: CurrentAccount, q: str = Query("", max_length=100),
                 muscle: str = Query("", max_length=80), equipment: str = Query("", max_length=80),
                 level: str = Query("", max_length=80), page: int = Query(1, ge=1, le=1_000_000)):
    with SessionLocal() as session:
        return browse_exercises(session, q, muscle.strip(), equipment.strip(), level.strip(), page)


@app.get("/api/exercises/{exercise_id}")
def library_detail(account: CurrentAccount, exercise_id: int = PathParam(gt=0, le=2_147_483_647)):
    with SessionLocal() as session:
        result = exercise_detail(session, exercise_id)
    if result is None:
        raise HTTPException(404, "Exercise not found.")
    return result


@app.post("/api/exercise")
def add_exercise(payload: ExerciseInput, account: CurrentAccount):
    """Save a whole session. Selecting an exercise does not add another load."""
    day = _parse_date(payload.on_date).isoformat()
    with SessionLocal.begin() as session:
        exercise = None
        if payload.exercise_id is not None:
            exercise = session.get(Exercise, payload.exercise_id, options=[EXERCISE_DETAILS])
            if exercise is None:
                raise HTTPException(422, "Exercise unavailable. Choose another or clear the selection.")
        heart_rate = {}
        if payload.heart_rate is not None and payload.heart_rate.has_input:
            timeline = load_timeline(session, account.id, day)
            if timeline is None or not is_valid_profile(timeline.current):
                raise HTTPException(409, "Complete your profile before recording heart rate.")
            profile = timeline.on(day)
            if profile is not timeline.current and not is_valid_profile(profile):
                raise HTTPException(409, "The profile for this training date is incomplete.")
            try:
                heart_rate = payload.heart_rate.snapshot(profile)
            except ProfileAgeChanged as exc:
                raise HTTPException(409, "Profile age changed. Reload before estimating.") from exc
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc

        log = ExerciseLog(
            user_id=account.id, performed_at=f"{day}T18:00:00",
            source="manual", **payload.model_dump(exclude={"on_date", "heart_rate"}), **heart_rate,
            volume_load=strength_volume(payload.sets, payload.reps, payload.weight_kg),
        )
        log.trimp, _ = session_trimp(log)
        session.add(log)
        session.flush()
        return dict(logged_session(log, exercise), on_date=day)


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
