"""Known loads, gaps and long memory from docs/e6-protocol.md."""

import pytest

from domain.load import ewma_windows, rolling_windows


@pytest.mark.parametrize("algorithm", [rolling_windows, ewma_windows])
def test_constant_no_baseline_and_one_day_step(algorithm):
    assert algorithm([]) == []
    assert algorithm([0] * 84)[-1].ratio is None
    daily = [100] * 84 + [200]
    windows = algorithm(daily)
    assert len(windows) == len(daily)
    assert windows[-2] == (700, 700)
    assert windows[-2].ratio == 1
    if algorithm == rolling_windows:
        assert windows[-1] == (800, 725)
        assert windows[-1].ratio == 1.10
    else:
        assert windows[-1] == (875, 748.3)
        assert windows[-1].ratio == 1.17


def test_independent_rolling_history_and_unknown_day():
    data = [100] * 28 + [None] + [0] * 28
    windows = rolling_windows(data)
    assert windows[5] == (None, None)
    assert windows[6] == (700, None)
    assert windows[26].chronic is None
    assert windows[27].ratio == 1
    assert windows[28] == windows[34] == (None, None)
    assert windows[35] == windows[-2] == (0, None)
    assert windows[-1] == (0, 0)
    assert all(w.ratio is None for w in windows[28:])


def test_rest_is_a_real_update_but_unknown_restarts_warmup():
    points = ewma_windows([100] * 84 + [0, None] + [200] * 84)
    assert points[82] == (None, None)
    assert points[83].ratio == 1
    assert points[84] == (525, 651.7)
    assert all(point == (None, None) for point in points[85:-1])
    assert points[-1] == (1400, 1400)


def test_ewma_remembers_an_impulse_outside_the_rolling_window():
    daily = [100] * 84 + [200] + [100] * 28
    assert rolling_windows(daily)[-1] == (700, 700)
    last = ewma_windows(daily)[-1]
    # The impulse has weight alpha * (1 - alpha)^28, not the entire state weight.
    assert last.acute == round(700 + 700 * (2 / 8) * (6 / 8)**28, 1)
    assert last.chronic == round(700 + 700 * (2 / 29) * (27 / 29)**28, 1)
    assert last.chronic > 700


def test_seed_and_warmup_scale_with_chronic_span():
    points = ewma_windows([100] + [0] * 5, acute_days=1, chronic_days=2)
    assert points[-2].ratio is None
    assert points[-1] == (0, round(700 / 3**5, 1))
    assert points[-1].ratio == 0


@pytest.mark.parametrize("acute,chronic", [(0, 28), (7, 7), (29, 28), (7, 28.5), (True, 28)])
def test_bad_spans(acute, chronic):
    with pytest.raises(ValueError):
        ewma_windows([1], acute_days=acute, chronic_days=chronic)


@pytest.mark.parametrize("algorithm", [rolling_windows, ewma_windows])
@pytest.mark.parametrize("bad", [-1, float("inf"), float("nan")])
def test_bad_loads(algorithm, bad):
    with pytest.raises(ValueError):
        algorithm([bad])
