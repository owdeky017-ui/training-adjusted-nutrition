"""Regression checks for remaining amounts and selected-day log changes."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import database
import main
from domain.deviation import deviation
from tests.fixtures import seed_database


class RemainingTests(unittest.TestCase):
    def compare(self, protein):
        targets = {"energy_kcal": 2800, "protein_g": 150, "carb_g": 350}
        return deviation(1800, protein, 200, targets)

    def test_three_units(self):
        result = self.compare(100)
        self.assertEqual({k: v["remaining"] for k, v in result.items()},
                         {"energy_kcal": 1000, "protein_g": 50, "carb_g": 150})

    def test_at_and_above_target(self):
        for amount in (150, 155, 190):
            row = self.compare(amount)["protein_g"]
            self.assertEqual(row["remaining"], 0)
            self.assertEqual(row["diff"], amount - 150)

    def test_within_tolerance(self):
        row = self.compare(142.2)["protein_g"]
        self.assertEqual(row["status"], "on target")
        self.assertEqual(row["remaining"], 7.8)


class SummaryTests(unittest.TestCase):
    day = "2026-12-20"

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "test.db"
        seed_database(db).close()
        self.enterContext(patch.object(database, "database_path", return_value=db))

    def snapshot(self):
        return main.summary(self.day, 7)["today"]

    def test_empty_day(self):
        day = self.snapshot()
        for key, goal in day["dynamic_targets"].items():
            self.assertEqual(day["deviation"][key]["remaining"], goal)
        self.assertEqual(day["incomplete_food_count"], 0)

    def test_food_add_delete_and_date_isolation(self):
        before = self.snapshot()
        main.add_food(main.FoodInput(raw_text="200g chicken breast", on_date=self.day))
        data = main.summary(self.day, 7)
        after = data["today"]
        self.assertEqual(after["deviation"]["protein_g"]["remaining"],
                         before["dynamic_targets"]["protein_g"] - 62)
        self.assertEqual(after["incomplete_food_count"], 0)
        self.assertEqual(main.summary("2026-12-21", 7)["food_logs"], [])
        main.delete_food(data["food_logs"][0]["id"])
        self.assertEqual(self.snapshot(), before)

    def test_unknown_food(self):
        before = self.snapshot()
        main.add_food(main.FoodInput(raw_text="unknownxyz", on_date=self.day))
        data = main.summary(self.day, 7)
        self.assertEqual(data["today"]["incomplete_food_count"], 1)
        self.assertEqual(data["today"]["deviation"], before["deviation"])
        main.delete_food(data["food_logs"][0]["id"])
        self.assertEqual(self.snapshot(), before)

    def test_workout_add_delete(self):
        before = self.snapshot()
        main.add_exercise(main.ExerciseInput(duration_min=60, rpe=7, on_date=self.day))
        data = main.summary(self.day, 7)
        after = data["today"]
        self.assertGreater(after["deviation"]["carb_g"]["remaining"],
                           before["deviation"]["carb_g"]["remaining"])
        main.delete_exercise(data["exercise_logs"][0]["id"])
        self.assertEqual(self.snapshot(), before)
