PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS profiles (
    user_id          INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    weight_kg        REAL NOT NULL,
    height_cm        REAL,
    age              INTEGER,
    sex              TEXT,
    hr_rest          REAL,
    hr_max           REAL,
    activity_factor  REAL NOT NULL DEFAULT 1.375,
    goal_type        TEXT NOT NULL DEFAULT 'maintain',
    protein_g_per_kg REAL NOT NULL DEFAULT 1.6,
    updated_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS foods (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    source        TEXT NOT NULL,
    source_id     TEXT NOT NULL,
    name          TEXT NOT NULL,
    name_norm     TEXT NOT NULL,
    brand         TEXT,
    kcal_100g     REAL,
    protein_100g  REAL,
    carb_100g     REAL,
    fat_100g      REAL,
    serving_g     REAL,
    serving_label TEXT,
    UNIQUE (source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_foods_name_norm ON foods(name_norm);

CREATE TABLE IF NOT EXISTS food_aliases (
    alias_norm TEXT    NOT NULL,
    food_id    INTEGER NOT NULL REFERENCES foods(id) ON DELETE CASCADE,
    PRIMARY KEY (alias_norm, food_id)
);

CREATE TABLE IF NOT EXISTS food_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    logged_at  TEXT NOT NULL,
    raw_text   TEXT NOT NULL,
    food_id    INTEGER REFERENCES foods(id),
    quantity_g REAL,
    kcal       REAL,
    protein_g  REAL,
    carb_g     REAL,
    fat_g      REAL,
    confidence REAL,
    method     TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_food_log_user_time ON food_log(user_id, logged_at);

CREATE TABLE IF NOT EXISTS exercises (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id         TEXT NOT NULL UNIQUE,
    name              TEXT NOT NULL,
    category          TEXT,
    level             TEXT,
    mechanic          TEXT,
    force             TEXT,
    equipment         TEXT,
    primary_muscles   TEXT,
    secondary_muscles TEXT,
    instructions      TEXT,
    image_urls        TEXT,
    met               REAL
);

CREATE TABLE IF NOT EXISTS exercise_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    performed_at TEXT NOT NULL,
    exercise_id  INTEGER REFERENCES exercises(id),
    sets         INTEGER,
    reps         INTEGER,
    weight_kg    REAL,
    duration_min REAL,
    rpe          REAL,
    hr_avg       REAL,
    volume_load  REAL,
    trimp        REAL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_exercise_log_user_time ON exercise_log(user_id, performed_at);
