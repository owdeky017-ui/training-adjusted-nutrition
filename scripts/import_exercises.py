"""Add a pinned, text-only Free Exercise DB snapshot to the selected SQLite database."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated
from urllib.request import urlopen

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator
from pydantic.alias_generators import to_camel
from sqlalchemy import insert, select

import database
from domain.exercises import FREE_EXERCISE_PREFIX
from models import Exercise

REVISION = "a304abf2afcf2d2e89db658431f2a1ae52b5ebf1"
URL = f"https://raw.githubusercontent.com/yuhonas/free-exercise-db/{REVISION}/dist/exercises.json"
SHA256 = "92bc8e1dc8f083023edfdf3e10eae7e829e9f64d3d3631d7d268b438b38dc248"
CACHE = database.DATA / f"free-exercise-db-{REVISION[:7]}.json"
Text = Annotated[str, Field(min_length=1)]


class ExerciseText(BaseModel):
    # Only these fields can reach the offline file or database. Ignore upstream images.
    model_config = ConfigDict(alias_generator=to_camel, strict=True, str_strip_whitespace=True)

    id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    name: Text
    category: Text
    level: Text
    mechanic: Text | None
    force: Text | None
    equipment: Text | None
    primary_muscles: list[Text] = Field(min_length=1)
    secondary_muscles: list[Text]
    instructions: list[str]

    @field_validator("instructions")
    @classmethod
    def clean_steps(cls, steps):
        return [step for step in steps if step]

    def values(self):
        row = self.model_dump(exclude={"id"})
        row["source_id"] = FREE_EXERCISE_PREFIX + self.id
        for key in ("primary_muscles", "secondary_muscles", "instructions"):
            row[key] = json.dumps(row[key], ensure_ascii=False)
        if not self.instructions:
            row["instructions"] = None
        return row


catalogue = TypeAdapter(list[ExerciseText])


def parse(raw):
    items = catalogue.validate_json(raw)
    if not items or len({item.id for item in items}) != len(items):
        raise ValueError("Expected a non-empty catalogue with unique exercise IDs.")
    return items


def download():
    with urlopen(URL, timeout=30) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Free Exercise DB snapshot differs from the pinned revision.")
    items = parse(raw)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=CACHE.parent) as tmp:
        clean = Path(tmp) / CACHE.name
        clean.write_bytes(catalogue.dump_json(items, by_alias=True, indent=2))
        clean.replace(CACHE)
    return items


def import_exercises(db, items):
    """Preserve existing catalogue IDs and any sessions that reference them."""
    existing = set(db.scalars(select(Exercise.source_id).where(
        Exercise.source_id.startswith(FREE_EXERCISE_PREFIX))))
    new = [item.values() for item in items if FREE_EXERCISE_PREFIX + item.id not in existing]
    if new:
        db.execute(insert(Exercise), new)
    return len(new)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Fetch and cache the verified text first.")
    args = parser.parse_args()
    if not args.download and not CACHE.is_file():
        parser.error("No text snapshot found. Run with --download first.")
    items = download() if args.download else parse(CACHE.read_bytes())
    with database.SessionLocal.begin() as db:
        added = import_exercises(db, items)
    print(f"{database.database_path().name}: Free Exercise DB {REVISION[:7]}, "
          f"{added} added, {len(items) - added} already present.")


if __name__ == "__main__":
    main()
