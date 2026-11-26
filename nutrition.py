"""Daily energy and nutrient targets.

Body data gives a resting requirement; activity and recent training load
move it. The resting estimate is Mifflin-St Jeor, the most widely validated
simple equation for adults.
"""


def bmr(weight_kg, height_cm, age, sex):
    """Resting metabolic rate, kilocalories per day (Mifflin-St Jeor)."""
    base = 10.0 * weight_kg + 6.25 * height_cm - 5.0 * age
    offset = 5.0 if sex == "male" else -161.0
    return round(base + offset)


def tdee(resting, activity_factor):
    """Daily expenditure including habitual activity."""
    return round(resting * activity_factor)


PROTEIN_BASE = 1.6
PROTEIN_HIGH = 2.0
CARB_LOW = 3.0
CARB_BASE = 5.0
CARB_HIGH = 6.0

HIGH_RATIO = 1.3
LOW_RATIO = 0.8


def targets(weight_kg, resting, activity_factor, ratio=None):
    """Daily energy and macronutrient targets for a given load ratio."""
    weight = float(weight_kg)

    if ratio is None:
        protein_factor = PROTEIN_BASE
        carb_factor = CARB_BASE
        energy_factor = 1.0
    elif ratio >= HIGH_RATIO:
        protein_factor = PROTEIN_HIGH
        carb_factor = CARB_HIGH
        energy_factor = 1.10
    elif ratio <= LOW_RATIO:
        protein_factor = PROTEIN_BASE
        carb_factor = CARB_LOW
        energy_factor = 0.90
    else:
        protein_factor = PROTEIN_BASE
        carb_factor = CARB_BASE
        energy_factor = 1.0

    return {
        "energy_kcal": round(tdee(resting, activity_factor) * energy_factor),
        "protein_g": round(weight * protein_factor),
        "carb_g": round(weight * carb_factor),
    }
