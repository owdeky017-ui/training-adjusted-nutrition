"""Review a CSV in memory and import valid rows together under the signed-in account."""
import csv
import io
import re
from datetime import date

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from auth import CurrentAccount
from database import SessionLocal
from domain.dates import within_days
from domain.exercises import SESSION_DETAILS
from domain.resolver import ConfirmFood, select_entry
from models import Exercise, ExerciseLog, FoodLog, ImportedRow

router = APIRouter(prefix="/api/logs", tags=["Personal logs"])
COLUMNS = ["import_id", "date", "type", "food", "duration_min", "rpe"]
MAX_ROWS = 500


class Upload(BaseModel):
    csv_text: str = Field(min_length=1, max_length=250_000)


class Training(BaseModel):
    duration_min: float = Field(gt=0, le=600)
    rpe: float = Field(ge=1, le=10)


def parse_row(row, user_id, db):
    day = date.fromisoformat(row["date"]).isoformat()
    if row["type"] == "exercise" and not row["food"]:
        values = Training(duration_min=row["duration_min"], rpe=row["rpe"])
        return ExerciseLog(user_id=user_id, performed_at=day + "T18:00:00",
                           session_type="general", source="csv", **values.model_dump())
    if (row["type"] != "food" or row["duration_min"] or row["rpe"]
            or not 1 <= len(row["food"]) <= 120):
        raise ValueError
    # CSV never offers fuzzy choices. Keep unknown text and flag exact duplicates.
    item = select_entry(db, row["food"], fuzzy=False)
    fields = ("food_id", "quantity_g", "kcal", "protein_g", "carb_g", "fat_g",
              "portion_source", "portion_reference", "method")
    return FoodLog(user_id=user_id, logged_at=day + "T12:00:00", raw_text=row["food"],
                   **{key: item[key] for key in fields})


def inspect_upload(db, user_id, text):
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    records, preview, errors, seen = [], [], [], set()
    try:
        if next(reader, None) != COLUMNS:
            raise HTTPException(422, "Expected columns " + ", ".join(COLUMNS))
        lines = []
        for fields in reader:
            if not fields:
                continue
            if len(lines) >= MAX_ROWS:
                raise HTTPException(422, "Upload at most 500 rows at a time.")
            lines.append((reader.line_num, [v.strip() for v in fields]))
    except csv.Error as exc:
        raise HTTPException(422, f"Malformed CSV near line {reader.line_num}.") from exc
    if not lines:
        raise HTTPException(422, "Add at least one row.")
    ids = [fields[0] for _, fields in lines]
    existing = set(db.scalars(select(ImportedRow.import_id).where(
        ImportedRow.user_id == user_id, ImportedRow.import_id.in_(ids))))
    for line, fields in lines:
        key = fields[0]
        if len(fields) != len(COLUMNS) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", key):
            errors.append({"line": line, "message": "Check the six columns and import ID."})
            continue
        if key in seen or key in existing:
            errors.append({"line": line, "message": "Duplicate or previously imported ID."})
            continue
        seen.add(key)
        row = dict(zip(COLUMNS, fields, strict=True))
        try:
            record = parse_row(row, user_id, db)
        except ConfirmFood:
            errors.append({"line": line, "message": "Choose a unique food name and specify the total weight in grams."})
            continue
        except ValueError:
            errors.append({"line": line, "message": "Check date, type, food or training values."})
            continue
        records.extend([ImportedRow(user_id=user_id, import_id=key), record])
        unmatched = isinstance(record, FoodLog) and record.food_id is None
        preview.append({**row, "line": line, "unresolved": unmatched})
    return {"rows": preview, "errors": errors}, records


@router.post("/csv/preview")
def review(upload: Upload, account: CurrentAccount):
    with SessionLocal() as db:
        return inspect_upload(db, account.id, upload.csv_text)[0]


@router.post("/csv")
def save(upload: Upload, account: CurrentAccount):
    try:
        with SessionLocal.begin() as db:
            report, records = inspect_upload(db, account.id, upload.csv_text)
            if report["errors"]:
                raise HTTPException(409, "Review the row errors before importing.")
            db.add_all(records)
        return {"imported": len(report["rows"])}
    except IntegrityError as exc:
        raise HTTPException(409, "Import conflict. Review the file again.") from exc


def _spreadsheet_label(value):
    if value and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@router.get("/export.csv")
def export(account: CurrentAccount, start: date, end: date):
    """Report the selected user's saved values, including manually confirmed weights."""
    if not 0 <= (end - start).days < 366:
        raise HTTPException(422, "Choose a range of 1 to 366 days.")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["date", "type", "food", "grams", "kcal", "protein_g", "carb_g",
                     "duration_min", "rpe", "session_type", "source", *SESSION_DETAILS, "exercise"])
    with SessionLocal() as db:
        foods = select(FoodLog).where(
            FoodLog.user_id == account.id, within_days(FoodLog.logged_at, start, end)
        ).order_by(FoodLog.logged_at, FoodLog.id)
        for log in db.scalars(foods):
            writer.writerow([log.logged_at[:10], "food", _spreadsheet_label(log.raw_text),
                             log.quantity_g, log.kcal, log.protein_g, log.carb_g]
                            + [""] * (5 + len(SESSION_DETAILS)))

        sessions = select(ExerciseLog, Exercise.name).outerjoin(
            Exercise, ExerciseLog.exercise_id == Exercise.id
        ).where(ExerciseLog.user_id == account.id, within_days(ExerciseLog.performed_at, start, end)
        ).order_by(ExerciseLog.performed_at, ExerciseLog.id)
        for log, name in db.execute(sessions):
            writer.writerow([log.performed_at[:10], "exercise", "", "", "", "", "",
                             log.duration_min, log.rpe, log.session_type, log.source,
                             *(getattr(log, field) for field in SESSION_DETAILS), _spreadsheet_label(name)])
    return Response(stream.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="personal-logs.csv"'})
