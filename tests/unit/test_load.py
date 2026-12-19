"""Tests for individual sessions and load ratios, independent of SQLite."""

import pytest

from domain.load import load_ratio, session_rpe, tanaka_hr_max, trimp


@pytest.mark.parametrize(
    "rpe, minutes, expected",
    [
        (7.5, 60, 450),
        (5, 30, 150),
        (8, 90, 720),
        (10, 120, 1200),
        (None, 60, None),
        (7, None, None),
    ],
)
def test_session_rpe(rpe, minutes, expected):
    assert session_rpe(rpe, minutes) == expected


def test_tanaka_hr_max():
    assert tanaka_hr_max(22) == 192.6


@pytest.mark.parametrize("sex, expected", [("male", 95.9), ("female", 108.8)])
def test_trimp_by_coefficient_set(sex, expected):
    assert trimp(60, 150, 60, 192.6, sex) == expected


def test_trimp_without_heart_rate():
    assert trimp(60, None, 60, 192.6) is None


@pytest.mark.parametrize("maximum", [55, 60])
def test_trimp_requires_positive_heart_rate_reserve(maximum):
    with pytest.raises(ValueError, match="hr_max must exceed hr_rest"):
        trimp(60, 150, 60, maximum)


def test_ratio_distinguishes_missing_baseline_from_no_recent_training():
    assert load_ratio(700, 0) is None
    assert load_ratio(0, 700) == 0
    assert load_ratio(700, 700) == 1
