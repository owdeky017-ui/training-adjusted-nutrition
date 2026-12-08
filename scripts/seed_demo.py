"""Populate data/fyp.db with a 6-week basketball demo dataset.

Keeps data/seed.sql untouched for unit tests while giving the web demo
18 everyday foods and three distinct load phases (normal, heavy, deload).
"""

from datetime import date, timedelta
from pathlib import Path
import sqlite3

from domain.load import acute_load, chronic_load, load_ratio
from domain.resolver import log_food

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
DB = DATA / "fyp.db"

FOODS = [
    ("usda_sr", "173944", "Chicken, breast, grilled", "chicken breast grilled", 165, 31.0, 0.0, 3.6, 120, "1 breast"),
    ("usda_sr", "174608", "Bread, whole wheat", "bread whole wheat", 247, 13.0, 41.0, 3.4, 38, "1 slice"),
    ("off", "3017620422003", "Porridge oats", "porridge oats", 375, 11.0, 60.0, 7.0, 40, "1 serving"),
    ("usda_sr", "169756", "White rice, cooked", "white rice cooked", 130, 2.7, 28.0, 0.3, 180, "1 bowl"),
    ("usda_sr", "169738", "Pasta, cooked", "pasta cooked", 158, 5.8, 31.0, 0.9, 200, "1 bowl"),
    ("usda_sr", "173424", "Egg, boiled", "egg boiled", 155, 13.0, 1.1, 11.0, 50, "1 egg"),
    ("usda_sr", "175168", "Salmon fillet, baked", "salmon fillet baked", 208, 20.0, 0.0, 13.0, 150, "1 fillet"),
    ("usda_sr", "170903", "Greek yogurt, plain", "greek yogurt plain", 97, 9.0, 3.6, 5.0, 150, "1 pot"),
    ("off", "5055966100011", "Whey protein powder", "whey protein powder", 400, 80.0, 8.0, 6.0, 30, "1 scoop"),
    ("usda_sr", "173945", "Banana, raw", "banana", 89, 1.1, 23.0, 0.3, 120, "1 medium"),
    ("usda_sr", "171265", "Whole milk", "whole milk", 61, 3.2, 4.8, 3.3, 250, "1 glass"),
    ("usda_sr", "174036", "Lean beef mince", "lean beef mince", 176, 26.0, 0.0, 8.0, 150, "1 serving"),
    ("usda_sr", "170030", "Potato, baked", "potato baked", 93, 2.5, 21.0, 0.1, 200, "1 medium"),
    ("usda_sr", "172470", "Peanut butter", "peanut butter", 588, 25.0, 20.0, 50.0, 15, "1 tbsp"),
    ("usda_sr", "175159", "Tuna, canned in water", "tuna canned", 116, 26.0, 0.0, 1.0, 120, "1 can"),
    ("usda_sr", "171688", "Apple, raw", "apple", 52, 0.3, 14.0, 0.2, 150, "1 medium"),
    ("usda_sr", "169098", "Orange juice", "orange juice", 45, 0.7, 10.4, 0.2, 250, "1 glass"),
    ("usda_sr", "170379", "Broccoli, steamed", "broccoli steamed", 35, 2.4, 7.2, 0.4, 100, "1 cup"),
]

ALIASES = [
    ("chicken breast", "chicken breast grilled"),
    ("wholemeal bread", "bread whole wheat"),
    ("bread", "bread whole wheat"),
    ("oats", "porridge oats"),
    ("porridge", "porridge oats"),
    ("rice", "white rice cooked"),
    ("white rice", "white rice cooked"),
    ("pasta", "pasta cooked"),
    ("egg", "egg boiled"),
    ("eggs", "egg boiled"),
    ("salmon", "salmon fillet baked"),
    ("greek yogurt", "greek yogurt plain"),
    ("yogurt", "greek yogurt plain"),
    ("whey protein", "whey protein powder"),
    ("whey", "whey protein powder"),
    ("protein shake", "whey protein powder"),
    ("bananas", "banana"),
    ("milk", "whole milk"),
    ("beef", "lean beef mince"),
    ("potato", "potato baked"),
    ("potatoes", "potato baked"),
    ("tuna", "tuna canned"),
    ("apples", "apple"),
    ("broccoli", "broccoli steamed"),
]

EXERCISES = [
    ("Squat_Barbell", "Barbell Squat", "strength", "intermediate", "barbell", '["quadriceps","glutes"]', 5.0),
    ("Bench_Press_Barbell", "Barbell Bench Press", "strength", "intermediate", "barbell", '["chest","triceps"]', 5.0),
    ("Deadlift_Barbell", "Barbell Deadlift", "strength", "intermediate", "barbell", '["hamstrings","lower back"]', 6.0),
    ("Pullup_Bodyweight", "Pull-Up", "strength", "intermediate", "body only", '["lats","biceps"]', 5.0),
    ("Overhead_Press_Barbell", "Barbell Overhead Press", "strength", "intermediate", "barbell", '["shoulders","triceps"]', 4.5),
    ("Basketball_Game", "Basketball, Game / Scrimmage", "interval", "intermediate", "none", '["quadriceps","calves"]', 8.0),
    ("Basketball_Drills", "Basketball, Shooting & Drills", "interval", "beginner", "none", '["quadriceps","shoulders"]', 6.5),
    ("Running_Steady", "Running, Steady Pace (10 km/h)", "endurance", "intermediate", "none", '["quadriceps","hamstrings"]', 9.8),
    ("Swimming_Freestyle", "Swimming, Freestyle Moderate", "endurance", "intermediate", "none", '["lats","shoulders"]', 7.0),
    ("Cycling_Road", "Cycling, Moderate Pace", "endurance", "beginner", "machine", '["quadriceps","glutes"]', 7.5),
]

NORMAL_WEEK = [(7.0, 50), None, (7.0, 50), None, (7.0, 50), (7.0, 50), None]
HEAVY_WEEK = [(9.0, 60), (8.0, 60), (8.0, 70), None, (9.0, 60), (8.0, 60), (8.0, 50)]
DELOAD_WEEK = [None, (6.0, 40), None, (6.0, 40), None, (6.0, 40), None]

MEALS_NORMAL = [
    ("08:00:00", "120g oats"),
    ("08:05:00", "250g milk"),
    ("13:00:00", "180g chicken breast"),
    ("13:05:00", "550g rice"),
    ("19:00:00", "350g pasta"),
    ("19:10:00", "200g banana"),
    ("21:00:00", "50g peanut butter"),
]

MEALS_HEAVY = [
    ("08:00:00", "120g oats"),
    ("08:05:00", "250g milk"),
    ("13:00:00", "180g chicken breast"),
    ("13:05:00", "550g rice"),
    ("19:00:00", "350g pasta"),
    ("19:10:00", "300g banana"),
    ("21:00:00", "50g peanut butter"),
]

MEALS_DELOAD = [
    ("08:30:00", "100g oats"),
    ("08:35:00", "250g milk"),
    ("13:00:00", "120g chicken breast"),
    ("13:05:00", "350g rice"),
    ("19:00:00", "200g salmon"),
    ("19:05:00", "250g potato"),
    ("21:00:00", "80g peanut butter"),
]


def main():
    """Rebuild data/fyp.db and seed the 6-week basketball demo dataset."""
    if DB.exists():
        DB.unlink()

    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript((DATA / "schema.sql").read_text(encoding="utf-8"))

    conn.execute(
        "INSERT INTO users (email, password_hash) VALUES (?, ?)",
        ("me@test.local", "placeholder"),
    )
    conn.execute(
        "INSERT INTO profiles "
        "(user_id, weight_kg, height_cm, age, sex, hr_rest, hr_max, activity_factor, protein_g_per_kg) "
        "VALUES (1, 78.0, 178.0, 22, 'male', 55.0, 192.6, 1.55, 1.6)"
    )

    conn.executemany(
        "INSERT INTO foods "
        "(source, source_id, name, name_norm, kcal_100g, protein_100g, carb_100g, fat_100g, serving_g, serving_label) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        FOODS,
    )
    food_ids = dict(conn.execute("SELECT name_norm, id FROM foods").fetchall())
    conn.executemany(
        "INSERT INTO food_aliases (alias_norm, food_id) VALUES (?, ?)",
        [(alias, food_ids[target]) for alias, target in ALIASES],
    )

    conn.executemany(
        "INSERT INTO exercises (source_id, name, category, level, equipment, primary_muscles, met) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        EXERCISES,
    )

    start = date(2026, 10, 18)
    schedule = NORMAL_WEEK * 4 + HEAVY_WEEK + DELOAD_WEEK

    for offset, session in enumerate(schedule):
        day = start + timedelta(days=offset)
        day_str = day.isoformat()

        if session is not None:
            rpe, mins = session
            conn.execute(
                "INSERT INTO exercise_log (user_id, performed_at, duration_min, rpe) "
                "VALUES (1, ?, ?, ?)",
                (f"{day_str}T18:00:00", mins, rpe),
            )

        if offset >= 14:
            if offset < 28:
                meals = MEALS_NORMAL
            elif offset < 35:
                meals = MEALS_HEAVY
            else:
                meals = MEALS_DELOAD

            for time_part, raw_text in meals:
                log_food(conn, 1, raw_text, f"{day_str}T{time_part}")

    conn.commit()

    for label, check_day in [("normal", "2026-11-14"), ("heavy ", "2026-11-21"), ("deload", "2026-11-28")]:
        a = acute_load(conn, 1, check_day, metric="session_rpe")
        c = chronic_load(conn, 1, check_day, metric="session_rpe")
        r = load_ratio(a, c)
        print(f"{label} ({check_day}): acute={a}, chronic={c}, ratio={r}")

    conn.close()


main()