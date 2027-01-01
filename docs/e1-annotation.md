# E1.1 · Independent food annotation guide

**Protocol 1.0 · 1 January 2027 · FR-08**

Use this guide to decide what an entry supports **before seeing either parser**.
The [blank worksheet](e1-annotation-template.csv) contains a header only.
No official examples, answers, catalogue selection, evaluation splits or scores
are released here. The application continues to return `confidence: null`.

## What to judge

For one free-text food entry in the interactive meal log, make three decisions.

1. Can the text identify a specific food in the declared catalogue?
2. Can its written quantity be converted to a defensible number of grams?
3. Should the interface save immediately, clarify something, or keep the text unresolved?

Record these decisions separately. A stated mass can be clear while the brand
is ambiguous. A unique food can lack a useful portion. A reference describes
a conversion under stated conditions. Measuring actual consumption, judging
nutritional adequacy and assessing nutrient value completeness are separate tasks.

### Independence and review

- Work from the original text, a declared candidate catalogue and independently
  inspectable evidence. Use the same input context for every judgement. Record
  the catalogue edition, available portion sources and policy version. Do not
  silently substitute a richer catalogue when a product is absent.
- Keep the annotation workspace free of resolver output, candidate rankings,
  screenshots of predictions, prior confidence values, API responses and food
  logs. Do not consult implementation branches to resolve an unclear phrase.
  Never derive labels from a later user choice. Existing regression examples,
  Stage 1 replays and this guide's illustrations are teaching material only.
- An author may write a fictional prompt around a source. The annotator can
  use only distinctions visible to the user in that prompt. A hidden intended
  brand, state or size is insufficient. Use one food at a time. Set mixed dishes
  requiring several separate records, conversational context and unusable
  source materials aside with a reason. Do not use personal logs.
- Record a first judgement and evidence locator. Check calculations independently
  from the original numbers. For doubts, request a second blind reading or
  record a dated self-check explicitly. Preserve both readings and the rationale
  for a revision. If the evidence cannot resolve a dispute, keep it pending.
  A genuine ambiguity in the text can be a valid, reviewed **ask** case.
- Keep original spellings, punctuation, articles and spacing. Write interpretations
  in separate fields. Give variants of a food or shared wording a common family
  note for later review. Do not assign partitions or choose a random seed here.

### Minimum working sequence

Read the verbatim phrase → record the source and catalogue scope → establish
identity → transcribe quantities and supporting evidence → calculate on paper
or with a calculator → choose the first action → assign assessability and review
status. If source evidence is missing, distinguish an incomplete search from
a documented absence. Keep any later system response in a separate workspace.

## Provenance and evidence

Record the text's origin separately from the evidence used to identify a food
and the evidence used for its mass. A checkable source needs a retrievable
locator, publisher or creator, edition or capture date, and an exact record or
label reference. Preserve leading zeros in IDs. A local database row number
cannot identify a food across installations.

| Source family | What to keep | What it can support |
| --- | --- | --- |
| Public catalogue | Dataset, edition, archive digest, food ID, description, brand and preparation | Identity after checking the description against the text. A nutrient basis of 100 g does not define a serving. |
| Food-specific portion | Same food and release, portion ID, measure ID and description, modifier, amount and gram weight | A conversion for that exact state, unit, size and edible basis. |
| Verifiable product label | Product code, market, variant, dated label or permitted photo and location of the serving statement | A serving quantity and mass for that product. Distinguish package contents, drained mass and the amount consumed. |
| Authored text or fixture | Author, date, revision and scenario or fixture locator | Wording, an explicit mass, or a clearly declared fictional serving for a rule check. Authorship alone cannot establish real-world mass. |

**Available source material, not a chosen test catalogue.** The following
local [USDA FoodData Central releases](https://fdc.nal.usda.gov/download-datasets/)
were checked at the archive and header level. Credit USDA Agricultural Research
Service. [FoodData Central](https://fdc.nal.usda.gov/) publishes its data under CC0.
Use the [Foundation Foods documentation](https://fdc.nal.usda.gov/Foundation_Foods_Documentation/)
to check the edible basis.

| Local file | Source and release | SHA-256 |
| --- | --- | --- |
| `sr.zip` | `usda_sr` 2018-04 | `b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0` |
| `foundation.zip` | `usda_foundation` 2025-04-24 | `56a169d02b6db1fdad7887f10bc01001cbb06393f0fae722c4afec20d3741a2d` |

For USDA, reconcile `food.csv` with `food_portion.csv` by source, release and
`fdc_id`. Read `measure_unit.csv` and both portion text fields. Unit 9999
alone does not identify a measure. Do not join records on a similar name,
carry a measure across releases or accept a reused ID with a conflicting
description. A dated branded or Open Food Facts extract may establish candidate
names only when its edition, provenance and use rights are documented.
An extract without a serving label cannot establish a mass. Keep any later
NHANES cross-check separate from this worksheet.

## How to label a record

### 1 · Establish identity

Look for plausible foods in the declared catalogue, including synonymous
wording and likely spelling corrections. Check brand, flavour, preparation,
raw versus cooked, drained versus total contents, and edible versus as-sold
weight. A missing qualifier matters when it changes the choice.

| `identity` | Decision | `accepted_foods` |
| --- | --- | --- |
| `unique` | One supported food | One source key |
| `equivalent` | Interchangeable records for the same product and state, justified by source evidence | All defensible keys |
| `ambiguous` | Different plausible products or states need a user choice | Empty. List alternatives in the evidence notes. |
| `absent` | A documented search of the declared catalogue finds no plausible food | Empty. Keep the search terms and scope. |
| `unverified` | Catalogue unavailable, identity conflict or review unfinished | Empty. Hold for review. |

A shared name, similar nutrient values or membership in the same food family
does not establish equivalence. If interchangeable records disagree about
a quantity basis, withhold that mass unless the text resolves it independently.

### 2 · Establish quantity

- Copy the original quantity phrase. Separate the number from the food name.
  Count words and fractions only when they denote quantity. Preserve digits
  in product names. Record singular and plural forms as one unit while keeping
  the original phrase. Half of a cup is 0.5 cup. Half of an unspecified pack
  needs a package size. A bare count requires a per-item reference.
- An explicit total in g or kg takes priority over an accompanying count.
  Multiply kg by 1,000. Do not multiply a stated total by the item count.
  If wording could mean per item or total, or two totals conflict, ask.
- A compatible portion requires the same product, preparation, unit, size and
  weight basis. Record the source amount and its corresponding grams together.
  Calculate **quantity × source grams ÷ source amount**. Keep the independent
  working. Never substitute a generic density, a different size, a full can for
  drained solids, or a per-100 g nutrition panel for a portion.
- Require positive finite numbers, including a nonzero denominator. Check the
  unrounded total against the project's inclusive 0.1–100,000 g input range.
  Record an invalid value in the raw text and give a reason. Do not replace it
  with a serving, zero or a guessed weight.
- Use decimal or rational arithmetic without intermediate rounding. Keep the
  expression for recurring fractions. For this protocol, compare a displayed
  total in **0.1 g** increments to the independently rounded reference, nearest
  tenth with exact ties to even. This is a declared convention for representation.
  It is not a physiological tolerance or fitted threshold.

| `mass_basis` | Evidence | `reference_g` |
| --- | --- | --- |
| `explicit` | A valid written total, including kg | Required |
| `specific` | A single verifiable, compatible conversion from an independently checked portion or product label | Required |
| `generic` | Only a documented general unit estimate is available | Empty |
| `default` | No stated quantity and a documented serving or fallback policy applies | Empty |
| `insufficient` | No applicable reference, an unclear size, conflicting bases or missing amount without a policy | Empty |
| `invalid` | Invalid numbers, denominator or range | Empty |

A source can establish the food without establishing its portion. Use
`insufficient` if a verified product lacks a matching measure. Use
`unverified` for identity only if the identity evidence itself is incomplete.
If several portion rows fit, require a choice unless they describe the same
state, unit and size with the same conversion. Document the agreement.

A generic estimate, default or fictional fixture weight may be captured in
`policy_g` to check a documented behaviour. It never substitutes for
`reference_g`. If a source has no relevant rule, leave both blank.

### 3 · Choose the first action

Apply the following order to the **interactive** entry, before any user intervention.
Use the written [food entry policy](stage-one.md#interpreting-food-records) and
[USDA review policy](usda-portions.md) for rule checks. Record any departure or
unsettled interpretation for review. CSV validation is outside this decision.

1. **Hold** an unverified or out-of-scope case. Leave the action blank.
2. **`unresolved`** when a checked catalogue contains no plausible match. Retain
   the wording. A valid explicit mass can still be recorded independently.
3. **`ask`** when a correction, brand, state, net weight, size or total must
   be confirmed. This includes an inferred typo, a short family suggestion,
   an invalid quantity for a known food, or selection of a USDA portion,
   even when only one such reference fits. Specify the missing decision.
4. **`auto_save`** only when identity is settled by a direct name or documented
   unambiguous alias and there is no review trigger. A valid written weight or
   a matching direct serving label can support this action. Where a declared
   generic or default policy permits immediate saving, label that action and
   check only the rule for the weight. Otherwise ask.

### 4 · Decide what is assessable

| Dimension | Include | Keep separate |
| --- | --- | --- |
| First action | Any reviewed, in-scope case, including absent and ambiguous foods | Held and disputed cases |
| Food identity | Reviewed `unique` or `equivalent` with justified source keys | Absent, ambiguous or unverified identities |
| Written mass | Reviewed `explicit` or `specific` with independent grams and working | Defaults, generic estimates, invalid and insufficient quantities |
| Joint automatic judgement | Both identity and mass assessable, with `auto_save` expected | Clarification, manual edits, policy-only masses and unresolved entries |

A known identity with no supported weight can still inform identity review.
An ambiguous food with explicit grams can inform mass review. An `ask` case
can have evidence for both dimensions while still requiring review. Correct
clarification is an action outcome. It is never an automatic joint success.
Keep a reason for every exclusion. A missing nutrient value does not erase
valid identity or mass evidence. Never encode missing evidence or an unresolved
result as a probability of zero.

## Worksheet dictionary

The UTF-8 CSV is an **empty design aid**. Import every column as text to
preserve IDs and literal entries. Disable formula interpretation. Quote CSV
fields containing commas, line breaks or double quotes. Use a period for
decimals and an empty cell for unavailable values. Never enter placeholder
zeroes. Repeatable keys use a vertical bar between values. Dates use YYYY-MM-DD.

| Field | Type and requirement | Instructions |
| --- | --- | --- |
| `sample_id` | Unique text, required for a future record | Opaque local identifier, independent of any system result. |
| `raw_text` | Verbatim text, required | One input before correction or translation. |
| `text_source` | Versioned locator, required | Author or dataset, date or edition, item locator and reuse basis. |
| `catalogue` | Versioned locator, required | Scope, release or manifest reference and available portion sources. |
| `protocol` | Version, required | Guide revision and dated policy or repository revision. |
| `family_note` | Text, required | Food concept and related template or paraphrase family. No split labels. |
| `food_stratum` | One code, required | Use the identity coverage table below. |
| `amount_stratum` | One code, required | Use the quantity coverage table below. |
| `tags` | Optional list | Overlapping features such as singular, plural, half, count word, brand, cooked or drained. |
| `identity` | One identity code, required | Use the identity decision table. |
| `accepted_foods` | List, conditional | Each key is `source@release:source_id`. Include only verified acceptable identities. |
| `identity_evidence` | Text, required | Source locator, brand, state, equivalence rationale, plausible alternatives or search scope for absence. |
| `quantity_phrase` | Verbatim text, conditional | Preserve what the writer supplied, even if invalid. Blank if omitted. |
| `quantity` | Positive decimal or fraction, conditional | Interpreted number for the controlling expression. Leave blank for an invalid or unknown number. |
| `unit` | Text, conditional | g, kg, item or a singular measure. Keep uncertain wording in the phrase. |
| `mass_basis` | One mass code, required | Use the mass evidence table. |
| `portion_locator` | Versioned locator, conditional | Mandatory for specific portions. Identify food, reference ID or label line, unit ID where available, size, state and modifier. For policy checks cite the rule. |
| `portion_amount` | Positive decimal or fraction, conditional | Number of matching units in a specific reference. |
| `portion_g` | Positive decimal, conditional | Grams for that reference amount. Supply together with portion_amount. |
| `working` | Text, conditional | Independent expression with units whenever a mass is supplied. Include the unrounded value or fraction. |
| `reference_g` | Decimal grams, conditional | Only explicit or specific evidence. Record the one-decimal result. |
| `policy_g` | Decimal grams, optional | Traceable rule value only. Mutually exclusive with reference_g. |
| `expected_action` | One action code, conditional | auto_save, ask or unresolved. Leave blank for a held record. |
| `reason` | Text, required | Explain the action, question to ask and all limitations or exclusions. |
| `food_assessable` | yes or no, required | Check identity independently of weight. |
| `mass_assessable` | yes or no, required | Check written quantity independently of identity where possible. |
| `joint_assessable` | yes or no, required | Requires both flags above and an automatic action. |
| `review_status` | One code, required | pending, reviewed or excluded. Only reviewed entries can have yes flags. |
| `review_note` | Dated text, required | Annotator code, review mode, second reading if available, disagreement and resolution. No personal details. |

**Before marking reviewed**, check that all mandatory and conditional fields
are present. Accepted keys must agree with the identity decision. Trace every
specific portion back to one compatible record. Recalculate the total, check
the range, confirm all three flags and write the reason. Leave the action
blank and all flags at no while a judgement is pending or excluded. Never
force a disputed label to fill a coverage target.

## Coverage plan

Plan **300–500 distinct texts**. The following **400** is a working allocation
for discussion, not a collected dataset or a sample-size guarantee. Each text
counts once in each table. The two margins describe the same 400 texts.
Where more than one code fits, take the first applicable row within its
table and keep other features in tags. Excluded and practice material do
not count towards these margins.

| Food stratum | Planned texts | Deliberate contrasts |
| --- | ---: | --- |
| `unknown` | 40 | Unsupported item versus a near neighbour |
| `brand` | 50 | Same name across brands, with and without a brand |
| `state` | 60 | Raw or cooked, fresh or canned, drained or total, size specified or missing |
| `typo` | 50 | Plausible correction versus multiple plausible readings |
| `short` | 40 | Family term versus a precise full description |
| `alias` | 60 | Documented alias, abbreviation or synonymous name |
| `standard` | 100 | Direct catalogue wording and numeric product names |

| Quantity stratum | Planned texts | Deliberate contrasts |
| --- | ---: | --- |
| `grams` | 100 | Explicit g, including a total alongside a count |
| `kilograms` | 40 | kg and equivalent g wording |
| `specific_portion` | 100 | Food-specific serving labels and public measures, including competing preparations |
| `general_measure` | 60 | Generic estimate versus missing or incompatible reference |
| `bare_count` | 40 | Count with and without per-item support |
| `omitted` | 60 | No quantity, with and without a documented default |

Classify a quantity by the wording before deciding its evidence strength.
A product-specific measure with competing sizes can still belong to
`specific_portion` and have `insufficient` mass evidence. Use `general_measure`
for household or container wording without a product-specific basis. A bare
count stays in `bare_count` even if an item weight can be verified. For a
name that could be both a short word and an alias, reserve `short` for a
family-level description and `alias` for a documented substitute name.

Within these margins, include singular and plural variants, halves, number
words, labels covering multiple units, and medium, cup, can and slice. Include
a borderline or invalid amount, same-name alternatives and missing nutrient
data. Cross at least one ambiguous identity with explicit mass and one clear
identity with unsupported mass. A missing unit reference, a failed search
and an unavailable source are three different situations. Record gaps and
adjust the proposal within 300–500 before collection. No group sufficiency
or population prevalence is claimed.

## Practice only and stopping point

Use these fictional prompts to check the instructions. They have no catalogue
IDs, no official sample numbers and no role in a later evaluation.

- Two products share the same name and the writer gives a total of 0.125 kg.
  Check that the annotator can retain 125.0 g and still ask which product.
- A unique direct product has a verified label stating three slices weigh
  84 g. Half a slice gives 0.5 × 84 ÷ 3 = 14.0 g. Check that the annotator
  records both the label amount and the label mass.
- A unique name has no stated amount. Even when the policy permits a default,
  the independent reference cell stays empty.
- A drained product has only a total-can label. Ask for the appropriate net
  weight. Never use that label as evidence of drained mass.

These are reasoning checks, not observations about parser performance or
agreement between people. Stop after the guide, dictionary, coverage and
practice checks. A separate decision is required to begin E1.2. This guide
does not authorise collecting or freezing answers, running comparisons,
calibrating a score or changing the interface.
