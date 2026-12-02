from domain.deviation import deviation

target = {"energy_kcal": 3000, "protein_g": 150, "carb_g": 400}

cases = [
    ("on_target",   2940, 156, 380),
    ("under",       2400,  90, 280),
    ("over",        3600, 180, 480),
    ("false_green", 2970, 105, 480),
]

for label, kcal, pro, carb in cases:
    res = deviation(kcal, pro, carb, target)
    summary = {k: (v["diff"], v["pct"], v["status"]) for k, v in res.items()}
    print(f"{label:11} =", summary)