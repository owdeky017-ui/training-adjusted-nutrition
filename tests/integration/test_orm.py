"""Compare the original SQLite schema with ORM mappings and check atomic writes."""

import pytest
from sqlalchemy import UniqueConstraint, inspect, select
from sqlalchemy.exc import IntegrityError

import database
from domain.resolver import log_food
from models import Base, ExerciseLog, FoodLog, User


def test_table_names(session):
    expected = set(Base.metadata.tables) | {"alembic_version"}
    assert set(inspect(session.connection()).get_table_names()) == expected


@pytest.mark.parametrize("name", sorted(Base.metadata.tables))
def test_mappings_match_migrated_schema(session, name):
    schema = inspect(session.connection())
    table = Base.metadata.tables[name]
    columns = schema.get_columns(name)
    assert [c["name"] for c in columns] == table.columns.keys()
    for column in columns:
        mapped = table.c[column["name"]]
        assert str(column["type"]) == str(mapped.type), column["name"]
        if not mapped.primary_key:
            assert column["nullable"] == mapped.nullable, column["name"]
    assert schema.get_pk_constraint(name)["constrained_columns"] == table.primary_key.columns.keys()
    assert {(i["name"], tuple(i["column_names"])) for i in schema.get_indexes(name)} == {
        (i.name, tuple(i.columns.keys())) for i in table.indexes
    }
    assert {tuple(u["column_names"]) for u in schema.get_unique_constraints(name)} == {
        tuple(u.columns.keys()) for u in table.constraints if isinstance(u, UniqueConstraint)
    }
    assert {
        (fk["constrained_columns"][0], fk["referred_table"], fk["referred_columns"][0])
        for fk in schema.get_foreign_keys(name)
    } == {
        (fk.parent.name, fk.column.table.name, fk.column.name) for fk in table.foreign_keys
    }


def test_failed_second_write_rolls_back_first(seeded_db):
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        with database.SessionLocal.begin() as db:
            log_food(db, 1, "100g oats", "2026-12-01T10:00:00")
            db.flush()
            assert db.scalar(select(FoodLog).where(FoodLog.raw_text == "100g oats")) is not None
            db.add(ExerciseLog(user_id=999, performed_at="2026-12-01T10:00:00"))
    with database.SessionLocal() as db:
        assert db.scalar(select(FoodLog).where(FoodLog.raw_text == "100g oats")) is None


def test_duplicate_user_email_rejected(session):
    existing = session.get(User, 1)
    session.add(User(email=existing.email, password_hash="fixture"))
    with pytest.raises(IntegrityError, match="UNIQUE"):
        session.flush()
