from domain.resolver import resolve
from tests.fixtures import TestSession

session = TestSession()

cases = [
    "200g chicken breast grilled",
    "2 slices wholemeal bread",
    "a bowl of porridge oats",
    "bread whole wheat",
    "wholemeal bread",
    "protein shake",
]

for text in cases:
    r = resolve(session, text)
    print("input      :", text)
    print("  normalised :", r["matched_key"])
    print("  method     :", r["method"])
    print("  food       :", r["name"] or "(no match)")
    print("  grams      :", r["quantity_g"], "| source:", r["portion_source"])
    print("  protein    :", r["protein_g"])
    print("  confidence :", r["confidence"])
    print()

session.close()
