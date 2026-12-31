"""PR #14 reference. No imports from the experiment or target functions."""

from datetime import date, timedelta

import pytest

from models import ExerciseLog

START = date(2028, 3, 6)
FIXED = (2771, 125, 390)
EXPECTED = {"normal": FIXED, "high": (3048, 156, 468), "deload": (2494, 125, 234)}
RATIOS = (
    1, 1, 1, 1, 1, 1, 1,
    1.12, 1.21, 1.21, 1.34, 1.34, 1.47, 1.47,
    1.42, 1.38, 1.38, 1.33, 1.33, 1.27, 1.27,
    1.09, 0.94, 0.94, 0.70, 0.70, 0.40, 0.40,
)
PHASES = ["normal"] * 10 + ["high"] * 9 + ["normal"] * 5 + ["deload"] * 4


def day(n):
    return (START + timedelta(days=n - 1)).isoformat()


def triple(result):
    return result["energy_kcal"], result["protein_g"], result["carb_g"]


@pytest.mark.parametrize("gap", [False, True])
def test_live_targets_match_frozen_calendar(session, summary, gap):
    for week, scale in enumerate([1] * 13 + [1.75, 1.75, 0.5], start=-12):
        for weekday, minutes, rpe, avg in [(1, 60, 5, 120), (2, 40, 6, 135),
                                           (4, 60, 6, 150), (6, 60, 7, 165)]:
            n = week * 7 + weekday
            heart = {} if gap and n == 11 else dict(hr_avg=avg, hr_rest=60, hr_max=180, hr_sex="male")
            session.add(ExerciseLog(user_id=1, performed_at=day(n) + "T18:00:00",
                                    session_type="basketball", duration_min=minutes * scale, rpe=rpe, **heart))
    session.commit()
    data = summary(day(28), days=28)
    assert len(data["series"]) == 28
    for n, row in enumerate(data["series"], 1):
        phase = PHASES[n - 1]
        assert (row["date"], row["ratio"], row["phase"]) == (day(n), RATIOS[n - 1], phase)
        assert tuple(row[key + "_fixed"] for key in ("energy", "protein", "carb")) == FIXED
        assert tuple(row[key + "_dynamic"] for key in ("energy", "protein", "carb")) == EXPECTED[phase]
        assert (row["trimp"]["ratio"] is None) == (gap and n >= 11)
        print(f"reference,{int(gap)},{n},{row['ratio']},{phase},"
              f"{row['energy_dynamic']},{row['protein_dynamic']},{row['carb_dynamic']}")
    for n in (9, 11, 25):
        today = summary(day(n))["today"]
        assert today["load"]["ratio"] == RATIOS[n - 1]
        assert triple(today["fixed_targets"]) == FIXED
        assert triple(today["dynamic_targets"]) == EXPECTED[PHASES[n - 1]]


def test_no_denominator_preserves_fixed_target(summary):
    today = summary(day(1))["today"]
    assert today["load"]["ratio"] is None
    assert today["load"]["phase"] == "baseline"
    assert triple(today["dynamic_targets"]) == triple(today["fixed_targets"]) == FIXED
