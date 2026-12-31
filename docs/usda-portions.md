# USDA portions and short food names

## Reproduce both catalogue checks safely

Use the original Stage 1 extracts (`sr.zip`, `foundation.zip`, `branded.csv`,
`off-short.csv`) in a single directory. Run from the repository root with the
project environment active. Each invocation redirects database access to its
own temporary SQLite file. The script checks the pinned counts, imports each
portion archive twice, compares all prior meal fields and simulates explicit
selections. No service, credentials or daily database are required.

```powershell
$extracts = '..\Project Files\Stage1-validation'
python -m scripts.check_portions $extracts --legacy
python -m scripts.check_portions $extracts
python -m pytest -q tests/integration/test_usda_portions.py tests/api/test_usda_review.py
```

Data supplied by USDA Agricultural Research Service, [FoodData Central](https://fdc.nal.usda.gov/)
(CC0), SR Legacy 2018-04 and Foundation 2025-04-24. See the [CSV field descriptions](https://fdc.nal.usda.gov/docs/Download_Field_Descriptions_Oct2020.pdf)
and [Foundation portions and weights](https://fdc.nal.usda.gov/Foundation_Foods_Documentation/).
Branded and Open Food Facts rows only reproduce the search environment.
No source archives are included.

## What the real extracts showed

With the original six examples, 433 names contained banana and 170 contained
tuna. Neither word had a full-name match. Before this change all six queries
below returned zero candidates. Each cell now counts selectable choices,
including cases where the user must enter total grams.

| Input | Original 44,096 foods | New fixture 44,098 foods |
| --- | ---: | ---: |
| banana / 120g banana / 1 medium banana | 4 / 4 / 4 | 5 / 5 / 5 |
| tuna / 120g tuna / 1 can of tuna | 15 / 15 / 11 | 15 / 15 / 11 |

The older chicken and bread examples occupy SR 173944 and 174608. The
archive identifies raw bananas and chicken breast roll. Joining by ID alone
would attach nine incorrect portions. Existing installations skip them.
Only the optional `python -m scripts.init_db --catalogue` for an **absent**
development database places the two examples under the fixture namespace.
The default seed remains reproducible. No record is relabelled in an existing
database. Never remove an existing database to enable the option.

| Archive and fixture | Read | Stored | Eligible for four units | Repeat inserts |
| --- | ---: | ---: | ---: | ---: |
| SR, original | 14,449 | 14,422 | 3,004 | 0 |
| SR, new | 14,449 | 14,431 | 3,007 | 0 |
| Foundation, either | 10,678 | 181 | 64 | 0 |

18 SR records had invalid numbers. 10,497 Foundation references were
outside the imported food catalogue. All 14,449 SR rows and 50 Foundation
rows use unit 9999. The original catalogue retained 14,603 records, including
11,246 undetermined measures, 172 unverified can states, 116 unsupported
measures and one state conflict. The 3,068 usable references cover 86 medium,
2,576 cup, 59 can and 347 slice records. All three original logs were unchanged.

## From source row to confirmed meal

1. **Import.** On an explicitly selected, backed-up database migrated to
   `0009`, load the matching food catalogue first. The separate write command
   `python -m scripts.import_portions --sr <sr.zip> --foundation <foundation.zip>`
   checks the dated archive directory, food type, source, FDC ID and description.
   It reads `measure_unit.csv` and preserves original fields from
   `food_portion.csv`. The unique key is source, release and portion ID.
   Replays skip existing keys. Unlinked and invalid rows are counted. Unusable
   but linked numeric rows retain a rejection reason. Downgrading to 0008
   discards this table and the new log snapshot.
2. **Interpret.** `domain/portions.py` accepts four units. Unit 9999 needs
   an unambiguous leading measure in the text. A medium slice does not
   describe a whole medium item. A can needs compatible food and contents.
   The parser conservatively excludes uncertain states. A compatible existing
   serving label still works. For these four units, SR and Foundation foods
   without a match no longer receive a generic cup or slice estimate.
3. **Find.** `domain/resolver.py` keeps exact names and aliases first.
   Interactive fallback checks a small set of raw banana names and tuna
   labels with fresh or canned state, before fuzzy suggestions. A can
   restricts tuna to canned records. The limit is 20 food identities before
   expanding portions. Other names may require a fuller description.
   Both dashboards start these new choices with a blank selection.
4. **Review.** Explicit g/kg takes priority. A short name alone requires a
   total. Otherwise select the preparation, size and appropriate net weight.
   If a reference does not fit, enter the actual total grams or leave the
   entry unresolved. CSV skips short-name suggestions and cannot confirm a
   reference. No new reference, even a unique one, is auto-saved.
5. **Save.** The client posts the local food and portion IDs and reviewed
   total. The server verifies the association, unit and state, computes
   `count × gram_weight / amount`, validates 0.1–100,000 g before rounding
   and scales the food's per-100 g nutrients. An edit that changes the displayed
   weight is manual. An unchanged reference saves its description, calculation,
   source, release, FDC ID and original portion ID in `food_log.portion_reference`.
   Earlier logs retain null snapshots. Confidence remains null.

| Verified food | USDA portion ID | Simulated decision |
| --- | --- | --- |
| SR 173944 raw bananas | 93515 | 1 medium, 118 g in the new fixture only |
| SR 173944 raw bananas | 93511 / 93512 | Half cup mashed, 112.5 g / one cup sliced, 150 g |
| SR 173709 tuna, drained | 93156 / 93158 | 165 g / 315 g for the specified 12.5 oz can |
| Foundation 334194 tuna, drained | 121697 / 121698 | 107 g drained allowed, 142 g total contents rejected |
| SR 172688 whole-wheat bread | 91108 | 2 × 32 g = 64 g |

These cases check lookup, provenance, conversion and preservation. They do
not measure real intake, automatic recognition accuracy or calibrated confidence.
No independent E1 labelling, nutrition target change or meal-level experiment
is included.
