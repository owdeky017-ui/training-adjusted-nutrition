import pytest


def test_workout_add_delete_recalculates_targets(client, summary):
    day = "2026-12-20"
    before = summary(day)
    payload = {"duration_min": 60, "rpe": 7, "on_date": day}
    response = client.post("/api/exercise", json=payload)
    assert response.status_code == 200
    assert response.json()["session_rpe"] == 420

    data = summary(day)
    after = data["today"]
    assert after["load"]["acute"] == 420
    assert after["deviation"]["carb_g"]["remaining"] > before["today"]["deviation"]["carb_g"]["remaining"]
    entry, = data["exercise_logs"]
    assert entry["session_rpe"] == 420
    path = f"/api/exercise/{entry['id']}"
    assert client.delete(path).status_code == 200
    assert summary(day) == before
    assert client.delete(path).status_code == 404


@pytest.mark.parametrize("minutes, rpe", [(None, 7), (60, None), (0, 7), (601, 7), (60, 0), (60, 11)])
def test_invalid_workout_rejected(client, minutes, rpe):
    response = client.post("/api/exercise", json={"duration_min": minutes, "rpe": rpe})
    assert response.status_code == 422


def test_invalid_workout_date(client):
    payload = {"duration_min": 60, "rpe": 7, "on_date": "bad-date"}
    assert client.post("/api/exercise", json=payload).status_code == 400
