# Stage 4.4a · Sport, goals and stored protein values

The question for E3 is whether two days with equal rolling session-RPE
produce the same daily targets when sport labels, goals or saved protein
values differ. This protocol fixes the expected answers before executing
the comparisons. It uses [PR #17 at 057c032](https://github.com/owdeky017-ui/training-adjusted-nutrition/tree/057c032791195041da41c76c37b8ee64f23b8d55)
and the [Stage 4.1 nutrient rules](nutrition-rules.md).

## Field provenance and scope

| Field | Origin, unit and input contract | Role in this version |
| --- | --- | --- |
| `session_type` | [Migration 0006](../migrations/versions/0006_training_session_fields.py) added a nullable label for a whole session. [ExerciseInput](../main.py) accepts general, strength, running, cycling, basketball or other. Omission defaults to general. [CSV import](../log_csv.py) uses general. Older rows can have SQL NULL. | The label guides [session details](../frontend/src/sessionLabels.js). [daily_loads](../domain/load.py) sums minutes × RPE across all recorded sessions with both inputs, in arbitrary load units. |
| `goal_type` | [Initial schema](../migrations/versions/0001_initial_sqlite_schema.py) and [Profile](../models.py) store non-null text, default maintain. Project planning lists maintenance, muscle gain and fat loss. Only maintain has a defined database default. | There is no validated vocabulary for choosing nutrient adjustments. Preserve an unfamiliar value as stored. Apply the same load calculation without inferring a goal from the sport. |
| `protein_g_per_kg` | Non-null real value, default 1.6 in the same schema and [seed](../data/seed.sql). Interpreted for this audit as grams of protein per kg body mass per day. | [targets](../domain/nutrition.py) uses its own 1.6 for fixed, baseline, normal and deload, and 2.0 for high. The equality between 1.6 and the column default can conceal an accidental override. |

[ProfileValues and ProfileEdit](../domain/profiles.py) allow weight, height,
age, sex and activity factor, plus the edit version for updates. Both
additional profile columns sit outside this contract and [ProfileHistory](../models.py).
New requests carrying either extra field should receive HTTP 422. Test
stored values in a disposable database. Reading a current goal or protein
value into a past day would lack an effective date for that value.

## Evidence and decisions

| Combination | What the source supports | Decision and evidence gap |
| --- | --- | --- |
| Single sport, general, other or missing label | [Foster et al. (2001)](https://pubmed.ncbi.nlm.nih.gov/11708692/) evaluated session-RPE in cycling and basketball. | Keep the recorded session contribution. A load-monitoring study supplies no calibrated sport-specific energy, protein or carbohydrate multiplier for this app. |
| Multiple sports on one day | [Thomas, Erdman and Burke (2016), carbohydrate table](https://www.andeal.org/files/files/Collaborations/Position_Athletic-Performance_2016March.pdf#page=8) relates fuelling to training demands, timing and individual context. | Add each session once. The reviewed evidence gives no rule to select a dominant sport or blend separate nutrition multipliers from two labels. Entry order has no priority. |
| Day with zero recorded sessions | The [rolling window](../domain/load.py) still includes earlier sessions. | Use the resulting band. A blank diary alone cannot identify intentional rest or justify a separate reduction. |
| Maintenance or muscle gain | [Jäger et al. (2017), positions 2–3](https://link.springer.com/article/10.1186/s12970-017-0177-8) discusses 1.4–2.0 g/kg/day for most exercising individuals in the context of building and maintaining muscle. | The range gives context for the existing values. A goal label alone supplies neither an individual protein setting nor a calibrated energy surplus. |
| Fat loss, unknown goal or conflicting protein setting | The same position statement discusses the specific context of resistance training during energy restriction. | The profile lacks a dated restriction protocol and a rule for resolving a saved value against the band. Keep the existing band. Unknown text has no assigned nutritional meaning. |

These are limits of the reviewed evidence. All sport-by-goal combinations
remain unsupported as independent nutrition adjustments. E3 assesses software
consistency for synthetic inputs. Equal calculated values do not establish
equal physiological requirements.

## Precomputed matrix

Cross every [scenario](nutrition-parameters.csv) with four stored goal strings
(`maintain`, `muscle_gain`, `fat_loss`, `legacy_unknown`) and two stored
protein values (1.6 and 1.8). The last three strings are test labels.
1.8 is a diagnostic input chosen because 78 × 1.8 = 140.4 rounds to 140 g,
distinct from both 125 g and 156 g. It has no role in the target formula.
This gives 14 × 4 × 2 = 112 comparisons.

Use the 78 kg, 178 cm, 22-year-old male seed profile with activity 1.55.
Use 27 November 2026 as the observation day. The earlier and yesterday
columns are minutes at RPE 6 on 13 and 26 November. Zero omits a session.
The two numbered groups describe the observation day in entry order.
Blank groups mean no session. The default row omits the label on submission.
NULL denotes an existing unlabelled session. Blank ratio means unavailable.

- A single 60 × 6 session and 30 × 8 plus 30 × 4 both give 360.
  With 360 earlier, the chronic mean is (360 + 360) / 4 = 180, so Q = 2.
- Hold the run at 360 and increase earlier minutes to 180 or 260.
  Chronic becomes 360 or 480. Q becomes 1.00 or 0.75.
- With no session today, 360 yesterday and 360 earlier give Q = 2.
  Only 360 earlier gives 0 / 90 = 0. No records give a zero denominator
  and an absent ratio. The three cases exercise high, deload and baseline.

The resting estimate is 1787.5 → 1788. Activity-adjusted energy is
1788 × 1.55 = 2771.4 → 2771. Fixed targets always equal (2771, 125, 390)
in kcal, protein g and carbohydrate g per day. The last three CSV columns
are the dynamic triples. Baseline and normal match fixed. Deload gives
(2771 × 0.90, 78 × 1.6, 78 × 3) → (2494, 125, 234). High gives
(2771 × 1.10, 78 × 2, 78 × 6) → (3048, 156, 468).

Require exact agreement on both load components, ratio, phase and all six
target values. Check the same date inside a later trend to exercise history.
Report agreement and maximum absolute error by nutrient. Preserve the
unsupported combinations above even if every software check passes.
