"""Validate and preserve heart-rate inputs for one session, independently of load."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from domain.load import tanaka_hr_max

READINGS = {"average": "hr_avg", "resting": "hr_rest", "maximum": "hr_max"}


class Reading(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    bpm: float = Field(strict=True, ge=1, le=300, multiple_of=0.1)
    source: Literal["manual", "device_reading"] = "manual"


class ProfileAgeChanged(Exception):
    """The estimate no longer corresponds to the age displayed on the form."""


class HeartRateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    average: Reading | None = None
    resting: Reading | None = None
    maximum: Reading | None = None
    estimate_for_age: int | None = Field(default=None, strict=True, ge=18, le=81)

    @property
    def has_input(self):
        return self.estimate_for_age is not None or any(
            getattr(self, name) is not None for name in READINGS
        )

    def snapshot(self, profile):
        values = {}
        for name, column in READINGS.items():
            reading = getattr(self, name)
            if reading is not None:
                values[column] = reading.bpm
                values[column + "_source"] = reading.source

        if self.estimate_for_age is not None:
            if self.maximum is not None:
                raise ValueError("Choose either an entered maximum or an age estimate.")
            # The submitted age is a stale-form check. Only the server profile supplies the input.
            if profile["age"] != self.estimate_for_age:
                raise ProfileAgeChanged
            values.update(hr_max=tanaka_hr_max(profile["age"]), hr_max_age=profile["age"],
                          hr_max_source="tanaka_2001")

        low, avg, high = (values.get(key) for key in ("hr_rest", "hr_avg", "hr_max"))
        if low is not None and high is not None and low >= high:
            raise ValueError("Maximum heart rate must be higher than resting heart rate.")
        if avg is not None and low is not None and avg < low:
            raise ValueError("Average heart rate cannot be lower than resting heart rate.")
        if avg is not None and high is not None and avg > high:
            raise ValueError("Average heart rate exceeds the maximum. Check both or omit the maximum.")
        if values:
            values["hr_sex"] = profile["sex"]
        return values


def saved_heart_rate(log):
    """Read the recorded snapshot only. A legacy average can have unknown provenance."""
    result = {}
    for name, column in READINGS.items():
        bpm = getattr(log, column)
        if bpm is not None:
            result[name] = {"bpm": bpm, "source": getattr(log, column + "_source")}
    if "maximum" in result and log.hr_max_age is not None:
        result["maximum"]["age"] = log.hr_max_age
    if log.hr_sex is not None:
        result["profile_sex"] = log.hr_sex
    return result
