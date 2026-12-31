"""SQLAlchemy mappings of the existing schema. Importing this module performs no DDL."""

from sqlalchemy import Double, ForeignKey, Index, REAL, Text, UniqueConstraint, text
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import FunctionElement
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class utc_timestamp(FunctionElement):
    """Preserve the text format used by the existing SQLite migrations."""
    type = Text()
    inherit_cache = True


@compiles(utc_timestamp, "sqlite")
def _sqlite_timestamp(element, compiler, **kw):
    return "datetime('now')"


@compiles(utc_timestamp, "postgresql")
def _postgres_timestamp(element, compiler, **kw):
    return """to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')"""


class Base(DeclarativeBase):
    # Match the existing SQLite REAL and TEXT columns, including ISO timestamps.
    type_annotation_map = {float: REAL().with_variant(Double(), "postgresql"), str: Text}


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    created_at: Mapped[str] = mapped_column(server_default=utc_timestamp())


class LoginSession(Base):
    """Only a digest of the random browser token is persisted."""

    __tablename__ = "login_sessions"
    __table_args__ = (
        Index("idx_sessions_user", "user_id"),
        Index("idx_sessions_expiry", "expires_at"),
    )

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[int]


class Profile(Base):
    __tablename__ = "profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    weight_kg: Mapped[float]
    height_cm: Mapped[float | None]
    age: Mapped[int | None]
    sex: Mapped[str | None]
    hr_rest: Mapped[float | None]
    hr_max: Mapped[float | None]
    activity_factor: Mapped[float] = mapped_column(server_default=text("1.375"))
    goal_type: Mapped[str] = mapped_column(server_default="maintain")
    protein_g_per_kg: Mapped[float] = mapped_column(server_default=text("1.6"))
    updated_at: Mapped[str] = mapped_column(server_default=utc_timestamp())


class ProfileHistory(Base):
    """Inputs replaced on valid_until, the first day of the next profile."""

    __tablename__ = "profile_history"

    user_id: Mapped[int] = mapped_column(ForeignKey("profiles.user_id", ondelete="CASCADE"), primary_key=True)
    valid_until: Mapped[str] = mapped_column(primary_key=True)
    weight_kg: Mapped[float]
    height_cm: Mapped[float]
    age: Mapped[int]
    sex: Mapped[str]
    activity_factor: Mapped[float]


class Food(Base):
    __tablename__ = "foods"
    __table_args__ = (
        UniqueConstraint("source", "source_id"),
        Index("idx_foods_name_norm", "name_norm"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str]
    source_id: Mapped[str]
    name: Mapped[str]
    name_norm: Mapped[str]
    brand: Mapped[str | None]
    kcal_100g: Mapped[float | None]
    protein_100g: Mapped[float | None]
    carb_100g: Mapped[float | None]
    fat_100g: Mapped[float | None]
    serving_g: Mapped[float | None]
    serving_label: Mapped[str | None]


class FoodPortion(Base):
    """One immutable observation in a specific release of a USDA archive."""

    __tablename__ = "food_portions"
    __table_args__ = (
        UniqueConstraint("source", "version", "portion_id"),
        Index("idx_portions_food_unit", "food_id", "unit"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id"))
    source: Mapped[str]
    version: Mapped[str]
    fdc_id: Mapped[str]
    food_name: Mapped[str]
    portion_id: Mapped[str]
    amount: Mapped[float]
    measure_unit_id: Mapped[str]
    measure_name: Mapped[str | None]
    portion_description: Mapped[str]
    modifier: Mapped[str]
    gram_weight: Mapped[float]
    unit: Mapped[str | None]
    rejection_reason: Mapped[str | None]


class FoodAlias(Base):
    __tablename__ = "food_aliases"

    alias_norm: Mapped[str] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), primary_key=True)


class FoodLog(Base):
    __tablename__ = "food_log"
    __table_args__ = (
        Index("idx_food_log_user_time", "user_id", "logged_at"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    logged_at: Mapped[str]
    raw_text: Mapped[str]
    food_id: Mapped[int | None] = mapped_column(ForeignKey("foods.id"))
    quantity_g: Mapped[float | None]
    kcal: Mapped[float | None]
    protein_g: Mapped[float | None]
    carb_g: Mapped[float | None]
    fat_g: Mapped[float | None]
    # Historical rule scores are retained only for archival compatibility.
    confidence: Mapped[float | None]
    method: Mapped[str | None]
    created_at: Mapped[str] = mapped_column(server_default=utc_timestamp())
    portion_source: Mapped[str | None]
    portion_reference: Mapped[str | None]


class ImportedRow(Base):
    """Stable external IDs prevent a repeated file from logging the same meal twice."""
    __tablename__ = "imported_rows"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    import_id: Mapped[str] = mapped_column(primary_key=True)


class Exercise(Base):
    __tablename__ = "exercises"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    category: Mapped[str | None]
    level: Mapped[str | None]
    mechanic: Mapped[str | None]
    force: Mapped[str | None]
    equipment: Mapped[str | None]
    primary_muscles: Mapped[str | None]
    secondary_muscles: Mapped[str | None]
    instructions: Mapped[str | None]
    image_urls: Mapped[str | None]
    met: Mapped[float | None]


class ExerciseLog(Base):
    __tablename__ = "exercise_log"
    __table_args__ = (
        Index("idx_exercise_log_user_time", "user_id", "performed_at"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    performed_at: Mapped[str]
    exercise_id: Mapped[int | None] = mapped_column(ForeignKey("exercises.id"))
    sets: Mapped[int | None]
    reps: Mapped[int | None]
    weight_kg: Mapped[float | None]
    duration_min: Mapped[float | None]
    rpe: Mapped[float | None]
    hr_avg: Mapped[float | None]
    volume_load: Mapped[float | None]
    trimp: Mapped[float | None]
    created_at: Mapped[str] = mapped_column(server_default=utc_timestamp())
    session_type: Mapped[str | None]
    source: Mapped[str | None]
    distance_km: Mapped[float | None]
    workout_kcal: Mapped[int | None]
    hr_rest: Mapped[float | None]
    hr_max: Mapped[float | None]
    hr_avg_source: Mapped[str | None]
    hr_rest_source: Mapped[str | None]
    hr_max_source: Mapped[str | None]
    hr_max_age: Mapped[int | None]
    hr_sex: Mapped[str | None]
