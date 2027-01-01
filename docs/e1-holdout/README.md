# E1.3 · Grouped holdout v1

Frozen 1 January 2027 against [E1.2](../e1-answers/README.md) at `7950b9b`.
[Membership](membership.csv) contains IDs only. Use this same file for both
resolver versions. The [distribution](distribution.json) counts labels and
available evidence. No prediction, accuracy or calibration was computed.

## Rules fixed before allocation

1. Join records sharing **any** source key, including ambiguous alternatives,
   alias targets, outside source identities and portion locators. Connect
   duplicate text after NFKC, case folding and punctuation/space normalisation.
   Also link the food wording after removing the annotated quantity phrase.
2. Keep the concept before the slash in each family note together across
   states, brands, spelling changes, synonyms and quantity variants. Collapse
   comma-qualified families to their common head and link related lime,
   turnip, taro and radish forms explicitly. This intentionally groups some
   distinct foods conservatively.
3. Link the cross-food templates for whole items with total grams, regular
   pack cans, water pack cans and boiled drained preparations without salt.
   Shared grammar such as a number followed by g or cup alone does not
   define a paraphrase. See `links()` for the exact keys. These rules cover
   the declared families and templates. They cannot rule out every possible
   semantic similarity.
4. Take connected components before allocating anything. Their IDs use the
   lowest sample number. Process larger components first. Seed **20270101**
   orders ties by the SHA-256 of `seed/group` and then `seed/group+split`.
   No seed search or prediction-based adjustment. Target 60/20/20 percent.
   Choose the smallest increase in squared deviation divided by target count,
   using row count (weight 8), each food, quantity and expected action class
   and each yes flag (weight 1). The implementation scales all costs equally.
   Whole-group isolation takes precedence over exact proportions.

## Frozen counts

| Set | Groups | Inputs | Largest | Food eligible | Mass eligible | Joint eligible |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 56 | 238 | 111 | 178 | 149 | 59 |
| Calibration | 22 | 81 | 20 | 58 | 49 | 19 |
| Final test | 22 | 81 | 16 | 57 | 53 | 15 |

All three contain the seven food strata, six quantity strata and three first
actions. Chained preparation and can templates explain the large development
component. In particular only four short inputs and six state inputs remain
in final test. The small joint counts limit later inference. Do not treat
the rows as independent observations or change the split after seeing outcomes.

## Version and access boundaries

[freeze.json](freeze.json) pins canonical LF hashes for the complete answer
panel, the two outputs and source files from exact Git commits. Use the
[historical resolver](../stage-one.md) at `ce048ca` and the candidate at
`7950b9b`. The latter uses interactive preview. Record missing capabilities
of the older resolver separately. The source pin includes dependency
specifications, not a fully locked future runtime. No evaluation adapter or
runtime comparison has been executed.

Both versions must see the identical 181 eligible records, 30 alias links,
287 SR source portions and direct label context. Never offer the 40 outside
records. Present only raw text and permitted catalogue inputs to a resolver.
Keep IDs for joining results externally. Keep automatic outcomes, requests for
clarification, confirmed results and user edits separate. A manual correction
cannot turn an initial error into an automatic success.

Use development for changes. Reserve calibration for a later authorised step.
Keep final test out of tuning, thresholds and model selection. The published
answer file is accessible, so isolation is procedural, with no claim of a
blinded human trial. A later change to source, rules or membership needs a
new documented version.

## Recheck from the repository root

```powershell
python -B -S docs/e1-answers/verify.py
python -B -S docs/e1-holdout/split.py --git
python -B -S docs/e1-holdout/check_holdout.py
```

The optional `--git` check needs both historical commits locally. The script
recreates both outputs in memory and rejects drift. The independent checks
include three pairwise comparisons, broken links, duplicate normalisation,
transitive closure, reversed input order and a changed digest. No database or
application import is needed.
