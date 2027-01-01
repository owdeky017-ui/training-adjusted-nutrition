# E1.2 · Independent food answers v1

**Frozen 2027-01-01 · FR-08 · 400 authored English inputs · 29 columns**

Use [answers.csv](answers.csv) with the [E1.1 dictionary](../e1-annotation.md)
and [manifest](SHA256SUMS). Import all columns as text, including GTINs and
fractions. The answers are expectations for a controlled catalogue. No parser
output, application database, user history, teaching row or regression result
was used to supply an answer. These counts describe the evidence available.
They give no accuracy, probability, calibration or intake estimate.

## What was available to the annotator

The declared panel `FDC-panel-v1` is the **181 candidate rows** of
[catalogue.csv](catalogue.csv), plus [30 controlled aliases](aliases.csv).
Only the 131 SR names and 50 branded US products in this panel are eligible.
A key comprises the release and the original FDC ID. For brands the direct
name is the brand name, one space and the description. There are 25 pairs
with identical descriptions and different brands. The published GTIN and
serving fields stay attached to each product. The panel omits Foundation,
Open Food Facts, demo entries and all other archive rows.

The other **40 outside rows** supply verifiable wording only. They are never
candidates, aliases or sources of portion weights. Search the eligible names,
brands and aliases using the distinctive terms in the evidence column, then
check the category and plausible synonyms. For example, cottage cheese
cannot establish the identity of feta. Absence applies only to this panel.
The full USDA archives contain the outside foods.

Source credit goes to USDA Agricultural Research Service,
[FoodData Central](https://fdc.nal.usda.gov/) (CC0). The
[download catalogue](https://fdc.nal.usda.gov/download-datasets/) identifies
the releases. These are the exact local CSV archives used.

| File | Release | SHA-256 |
| --- | --- | --- |
| sr.zip | SR Legacy 2018-04 | b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0 |
| branded.zip | Branded 2025-04-24 | a870f303ac28d837d516c6f3a7a98dce19b52279ca45ca6143c0c2e01bf51de1 |

- Check names in each release's `food.csv`. The [SR inventory](sr-portions.csv)
  retains **all 287** linked `food_portion.csv` rows, including competing
  preparations. All use measure ID 9999 (undetermined in `measure_unit.csv`).
  Read the modifier and portion description together with the food. Use edible
  weights for the stated preparation. Require the exact can size and contents.
  Do not default from a larger population of similar foods.
- Check `branded_food.csv` by FDC ID, US market, brand and GTIN. Only use
  the serving size in grams paired with its actual household text. Ten inputs
  use direct serving labels. SR measures always require confirmation under
  the [USDA review policy](../usda-portions.md). A direct product label
  follows the separate [interactive rule](../stage-one.md#interpreting-food-records).
- For branded products the target column lists only records with a nonempty
  amount in `food_nutrient.csv` for protein (1003), carbohydrate by difference
  (1005) or kcal (1008). The SR column is unused. Six brand-qualified inputs
  have a missing target. Keep the identity and independently supported mass.
  No nutrient error was calculated.

## How to read or repeat the review

CX denotes Codex, the sole author and reviewer. Prompts are constructed
scenarios, including the written quantities. They are not observed meals.
The sample ID in `text_source` locates each original prompt in this edition.
Food strata were prepared in seven batches. Descriptions were copied directly,
paired across states or brands, shortened to families, deliberately misspelled,
or expressed using the authored aliases. These aliases reorder descriptors or
use wording already present in a name, such as cilantro. They are a study
vocabulary, with no claim about installed aliases or population use.

1. For a fresh reading, expose only the raw entry and the permitted panel,
   omitting outside rows. Read the protocol and written policies at
   [eac81ee](https://github.com/owdeky017-ui/training-adjusted-nutrition/tree/eac81eefd5cca5cd7034d74392f59ea1ad7e19e6/docs).
   Keep the answer sheet and system behaviour out of view. Check product,
   state, identity and alternatives against the visible terms.
2. Compare the reading to the retained identity and evidence. Only unique
   foods have accepted keys in v1. The 67 ambiguous rows include 25 unbranded
   pairs, 40 short terms and two misspellings with multiple plausible readings.
   The 40 documented absences require an unresolved action. No interchangeability
   was assumed. No pending or excluded entry is in this release.
3. Reconcile the written quantity, then use the exact cited source numbers.
   Initial calculations used rational arithmetic. The independent arithmetic
   check uses Decimal, divides source grams by source amount first, checks the
   raw range and rounds once to tenths, ties to even. F0339 gives 83.2 g from
   83.25 g. F0346 and F0374 are invalid before rounding.
4. Check the first action and the three eligibility flags separately. An
   inferred spelling correction requires confirmation. A direct, unambiguous
   name or controlled alias can use the documented 100 g fallback when no
   amount is supplied. For the five branded cups without a matching label
   the general cup rule outside SR and Foundation is treated as an automatic
   policy action. No generic gram amount is asserted. Neither rule provides
   a reference mass. Missing or competing evidence stays blank.
5. The dated self-check combined review of source terms and exceptions with
   scripted checks on every row. The original judgement, exact working and
   rationale remain in the sheet. No independent human adjudication or
   inter-rater agreement is claimed. Checks of the listed terms cannot prove
   semantic completeness. Any substantive correction needs a documented new
   revision with the old reading preserved.

| Evidence example | Decision |
| --- | --- |
| F0042 · 65 g of 7 GRAIN BREAD | Keep 65.0 g and ask which brand. The 7 belongs to the product. |
| F0043 · PUBLIX cooked ham | 1.25 slices × 56 g ÷ 2 slices = 35.0 g from a direct label. |
| F0093 / F0094 · carrots in a 303 × 406 can | SR 86568 gives 454 g including liquid. SR 86572 gives 284 g drained. Ask in both cases. |
| F0114 · cup of raw strawberries | Four preparations give different weights. Ask and leave the grams blank. |
| F0391 · 12 raw blueberries | SR 89239 gives 68 g for 50 berries. 12 × 68 ÷ 50 = 16.32 g, shown as 16.3 g. Ask. |

## Coverage and limits

| Batch | Entries | Assessable food | Assessable mass | Joint automatic |
| --- | ---: | ---: | ---: | ---: |
| Unknown | 40 | 0 | 15 | 0 |
| Brand | 50 | 25 | 25 | 20 |
| State | 60 | 60 | 44 | 15 |
| Typo | 50 | 48 | 33 | 0 |
| Short | 40 | 0 | 15 | 0 |
| Alias | 60 | 60 | 42 | 20 |
| Standard | 100 | 100 | 77 | 38 |
| **Total** | **400** | **293** | **251** | **93** |

The same inputs include 100 g expressions, 40 kg expressions, 100 custom
portions, 60 household measures, 40 bare counts and 60 omitted quantities.
Of the 100 portion prompts, 98 have a matching reference and two need a
preparation. Another 15 bare counts have an item reference. In total 138
written masses and 113 specific conversions (103 SR, 10 branded) support mass
checks. The remaining 149 consist of 122 insufficient, 20 default, five
generic and two invalid cases. Expected first actions are 113 automatic saves,
247 questions and 40 unresolved entries.

The panel favours produce, exact catalogue wording and designed contrasts.
Many prompts share foods or templates. It is unsuitable for prevalence or
independent-population claims. Family notes are descriptive. No partition,
random seed, parser comparison or confidence score is supplied.

## Verify from the repository root

Use Python 3.11+ with its standard library. The first command works offline
from the repository. The second requires both original ZIPs, streams the
large branded tables and checks the full selected extracts without importing
anything. The archive folder can be elsewhere.

```powershell
python -B -S docs/e1-answers/verify.py
python -B -S docs/e1-answers/verify_sources.py "..\Project Files\Stage1-validation"
```

The manifest covers four UTF-8 data files using LF. The offline audit checks
the header, declared margins, unique prompts, evidence links, visible
qualifiers, amounts, conversions, action and flag consistency, then the
digests. The extract check compares the original ZIP digests and raw fields.
Neither check invokes a resolver or connects to SQLite.
