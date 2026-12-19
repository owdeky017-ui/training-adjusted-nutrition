"""Check the ORM against the original SQL schema and disposable data."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError

import database
import main
from domain.resolver import log_food
from models import Base, ExerciseLog, Food, FoodLog, User
from scripts import import_foods
from tests.fixtures import seed_database


class OrmTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        db = Path(tmp) / "fixture.db"
        seed_database(db).close()
        self.enterContext(patch.object(database, "database_path", return_value=db))

    def test_mappings_match_original_schema(self):
        with database.SessionLocal() as session:
            schema = inspect(session.connection())
            self.assertEqual(set(schema.get_table_names()), set(Base.metadata.tables))
            for name, table in Base.metadata.tables.items():
                with self.subTest(table=name):
                    columns = schema.get_columns(name)
                    self.assertEqual([c["name"] for c in columns], table.columns.keys())
                    for c in columns:
                        mapped = table.c[c["name"]]
                        self.assertEqual(str(c["type"]), str(mapped.type))
                        if not mapped.primary_key:
                            self.assertEqual(c["nullable"], mapped.nullable)
                    self.assertEqual(schema.get_pk_constraint(name)["constrained_columns"],
                                     table.primary_key.columns.keys())
                    self.assertEqual(
                        {(i["name"], tuple(i["column_names"])) for i in schema.get_indexes(name)},
                        {(i.name, tuple(i.columns.keys())) for i in table.indexes},
                    )
                    self.assertEqual(
                        {(fk["constrained_columns"][0], fk["referred_table"], fk["referred_columns"][0])
                         for fk in schema.get_foreign_keys(name)},
                        {(fk.parent.name, fk.column.table.name, fk.column.name) for fk in table.foreign_keys},
                    )

    def test_failed_second_write_rolls_back_first(self):
        with self.assertRaises(IntegrityError):
            with database.SessionLocal.begin() as s:
                log_food(s, 1, "100g oats", "2026-12-01T10:00:00")
                s.flush()
                s.add(ExerciseLog(user_id=999, performed_at="2026-12-01T10:00:00"))
        with database.SessionLocal() as s:
            self.assertIsNone(s.scalar(select(FoodLog).where(FoodLog.raw_text == "100g oats")))

    def test_other_users_logs_excluded_and_cannot_be_deleted(self):
        before = main.summary(days=7)
        with database.SessionLocal.begin() as s:
            other = User(email="second@example.org", password_hash="fixture")
            s.add(other)
            s.flush()
            entry = FoodLog(user_id=other.id, logged_at="2026-11-28T12:00:00", raw_text="oats", kcal=100)
            workout = ExerciseLog(user_id=other.id, performed_at=entry.logged_at, duration_min=60, rpe=7)
            s.add_all([entry, workout])
            s.flush()
            food_id, workout_id = entry.id, workout.id
        self.assertEqual(before, main.summary(days=7))
        for delete, key in [(main.delete_food, food_id), (main.delete_exercise, workout_id)]:
            with self.assertRaises(HTTPException) as error:
                delete(key)
            self.assertEqual(error.exception.status_code, 404)
        with database.SessionLocal() as s:
            self.assertIsNotNone(s.get(FoodLog, food_id))
            self.assertIsNotNone(s.get(ExerciseLog, workout_id))

    def test_incomplete_food_values_stay_unknown(self):
        with database.SessionLocal.begin() as s:
            s.get(Food, 1).protein_100g = None
        entry = main.add_food(main.FoodInput(raw_text="200g chicken breast"))
        self.assertIsNone(entry["protein_g"])
        self.assertEqual(entry["kcal"], 330)
        self.assertEqual(main.summary(days=7)["today"]["incomplete_food_count"], 1)

    def test_duplicate_import(self):
        record = {"description": "Fixture", "fdcId": 987654, "foodNutrients": [
            {"nutrientNumber": n, "unitName": "KCAL" if n == "208" else "G", "value": 10}
            for n in ("208", "203", "204", "205")
        ]}
        with patch.object(import_foods, "fetch_page", return_value=[record]), redirect_stdout(StringIO()):
            import_foods.import_foods()
            import_foods.import_foods()
        with database.SessionLocal() as s:
            count = s.scalar(select(func.count()).select_from(Food).where(Food.source_id == "987654"))
            self.assertEqual(count, len(import_foods.DATASETS))
