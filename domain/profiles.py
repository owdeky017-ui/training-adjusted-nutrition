"""Daily profile versions for the nutrition calculator."""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select, update

from domain.nutrition import bmr, targets
from models import Profile, ProfileHistory


class ProfileValues(BaseModel):
    """The same five inputs are required at setup and on every edit."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    weight_kg: float = Field(gt=0, le=700)
    height_cm: float = Field(gt=0, le=300)
    age: int = Field(ge=1, le=120)
    sex: Literal["male", "female"]
    activity_factor: float = Field(ge=1, le=3)

    @model_validator(mode="after")
    def check_targets(self):
        # Even the lowest band must produce positive denominators for deviation().
        resting = bmr(self.weight_kg, self.height_cm, self.age, self.sex)
        lowest = targets(self.weight_kg, resting, self.activity_factor, 0)
        if min(lowest.values()) <= 0:
            raise ValueError("These inputs cannot produce positive nutrition targets.")
        return self


class ProfileEdit(ProfileValues):
    version: str = Field(min_length=1, max_length=64)


def is_valid_profile(values):
    """Legacy rows can contain missing inputs or values outside today's ranges."""
    try:
        ProfileValues.model_validate(values)
    except ValidationError:
        return False
    return True


def _values(row):
    # Other profile settings, such as heart rate, are outside this editor.
    return {name: getattr(row, name) for name in ProfileValues.model_fields}


@dataclass
class ProfileTimeline:
    version: str
    dates: list[str]
    values: list[dict]

    @property
    def current(self):
        return self.values[-1]

    def on(self, day):
        # A change applies on the date itself. Earlier dates use the baseline.
        return self.values[bisect_right(self.dates, day)]

    def as_dict(self, today):
        return {
            "current": self.current,
            "version": self.version,
            "effective_on": today,
            "history": [
                {"effective_from": start, **values}
                for start, values in zip([None, *self.dates], self.values, strict=True)
            ],
        }


def load_timeline(db, user_id, start=None):
    """Read the current profile and its archives together, once per date range."""
    join = Profile.user_id == ProfileHistory.user_id
    if start is not None:
        join = join & (ProfileHistory.valid_until > start)
    rows = db.execute(
        select(Profile, ProfileHistory)
        .outerjoin(ProfileHistory, join)
        .where(Profile.user_id == user_id)
        .order_by(ProfileHistory.valid_until)
    ).all()
    if not rows:
        return None
    current = rows[0][0]
    prior = [old for _, old in rows if old is not None]
    return ProfileTimeline(
        current.updated_at,
        [old.valid_until for old in prior],
        [_values(old) for old in prior] + [_values(current)],
    )


class ProfileConflict(Exception):
    """The form is stale or the clock has moved behind a saved change."""


def update_profile(db, user_id, edit, today):
    """Archive the previous day and update the live row in one transaction."""
    previous = load_timeline(db, user_id)
    if previous is None:
        return None
    if previous.version != edit.version or (previous.dates and previous.dates[-1] > today):
        raise ProfileConflict
    values = edit.model_dump(exclude={"version"})
    if values == previous.current:
        return previous

    # Compare again in SQL so two requests reading the same version cannot both win.
    result = db.execute(
        update(Profile)
        .where(Profile.user_id == user_id, Profile.updated_at == edit.version)
        .values(**values, updated_at=datetime.now(timezone.utc).isoformat(timespec="microseconds"))
    )
    if result.rowcount != 1:
        raise ProfileConflict
    first_edit_today = not previous.dates or previous.dates[-1] != today
    if first_edit_today and is_valid_profile(previous.current):
        db.add(ProfileHistory(user_id=user_id, valid_until=today, **previous.current))
    db.flush()
    return load_timeline(db, user_id)
