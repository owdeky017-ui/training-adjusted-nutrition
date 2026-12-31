"""Fixed arithmetic from docs/trimp-reference.md, independent of the application."""
import pytest

from domain.load import trimp


@pytest.mark.parametrize("case,minutes,avg,rest,maximum,sex,expected", [
    ("run-m", 60, 120, 60, 180, "male", 50.1),
    ("run-f", 60, 120, 60, 180, "female", 59.5),
    ("cycle-m", 30, 150, 60, 180, "male", 60.8),
    ("cycle-f", 30, 150, 60, 180, "female", 67.7),
    ("basketball", 90, 150, 60, 180, "male", 182.3),
    ("strength", 45, 90, 60, 180, "male", 11.6),
    ("at-rest", 30, 60, 60, 180, "female", 0.0),
    ("upper-limit", 25, 180, 60, 180, "male", 109.1),
    ("estimated", 30, 150, 55, 192.6, "male", 49.9),
])
def test_trimp_reference(case, minutes, avg, rest, maximum, sex, expected):
    actual = trimp(minutes, avg, rest, maximum, sex)
    print(f"reference,{case},{expected},{actual},{abs(expected - actual)}")
    assert actual == expected


@pytest.mark.parametrize("missing", range(5))
def test_trimp_missing_is_not_zero(missing):
    values = [60, 120, 60, 180, "female"]
    values[missing] = None
    assert trimp(*values) is None


def test_trimp_does_not_infer_sex():
    assert trimp(60, 120, 60, 180) is None


@pytest.mark.parametrize("minutes,avg,rest,maximum,sex", [
    (60, 120, 60, 180, "unknown"), (60, 120, 60, 180, ""),
    (60, 59, 60, 180, "male"), (60, 181, 60, 180, "female"),
    (60, 60, 60, 60, "female"), (60, 120, 0, 180, "male"),
    (0, 120, 60, 180, "male"), (-1, 120, 60, 180, "female"),
    (60, float("nan"), 60, 180, "male"), (60, 120, 60, float("inf"), "female"),
])
def test_trimp_rejects_invalid_values(minutes, avg, rest, maximum, sex):
    with pytest.raises(ValueError):
        trimp(minutes, avg, rest, maximum, sex)
