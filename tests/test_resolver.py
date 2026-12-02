import sqlite3
from pathlib import Path
from domain.resolver import resolve

DB = Path(__file__).resolve().parent.parent / "data" / "fyp.db"

conn = sqlite3.connect(DB)
conn.execute("PRAGMA foreign_keys = ON")

cases = [
    "200g chicken breast grilled",
    "2 slices wholemeal bread",
    "a bowl of porridge oats",
    "bread whole wheat",
    "wholemeal bread",
    "protein shake",
]

for text in cases:
    r = resolve(conn, text)
    print("input      :", text)
    print("  normalised :", r["matched_key"])
    print("  method     :", r["method"])
    print("  food       :", r["name"] or "(no match)")
    print("  grams      :", r["quantity_g"], "| source:", r["portion_source"])
    print("  protein    :", r["protein_g"])
    print("  confidence :", r["confidence"])
    print()

conn.close()
