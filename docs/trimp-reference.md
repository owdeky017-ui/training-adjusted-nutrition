# TRIMP hand calculations · Stage 3.3

These synthetic cases were fixed before testing the implementation. For the
Banister variant, see [the equations under Objective Measures of Internal Training Load](https://pmc.ncbi.nlm.nih.gov/articles/PMC7240108/).
The account's training-date sex selects the coefficients saved indirectly in
the session snapshot. This is a check of the software, not a validation of
individual physiological responses.

For minutes D and heart rates in bpm, let r = (average − resting) / (maximum − resting).
Calculate D × r × A × exp(B × r) in arbitrary units (AU). Use the full r until
the final rounding to one decimal per session.

## One run with two coefficient sets

60 minutes, average 120, resting 60, maximum 180. The reserve fraction is
(120 − 60) / (180 − 60) = 60 / 120 = 0.5.

- Male coefficients A = 0.64 and B = 1.92 give 60 × 0.5 × 0.64 × exp(0.96)
  = 19.2 × 2.61169647 = 50.144572… → **50.1 AU**.
- Female coefficients A = 0.86 and B = 1.67 give 60 × 0.5 × 0.86 × exp(0.835)
  = 25.8 × 2.30481405 = 59.464202… → **59.5 AU**.

## Reference cases

| Case | Minutes | Average / rest / max | Sex | r | Product before rounding | Expected AU |
| --- | ---: | --- | --- | ---: | --- | ---: |
| Run M | 60 | 120 / 60 / 180 | male | 0.5 | 19.2 × exp(0.96) | 50.1 |
| Run F | 60 | 120 / 60 / 180 | female | 0.5 | 25.8 × exp(0.835) | 59.5 |
| Cycle M | 30 | 150 / 60 / 180 | male | 0.75 | 14.4 × exp(1.44) | 60.8 |
| Cycle F | 30 | 150 / 60 / 180 | female | 0.75 | 19.35 × exp(1.2525) | 67.7 |
| Basketball | 90 | 150 / 60 / 180 | male | 0.75 | 43.2 × exp(1.44) | 182.3 |
| Strength | 45 | 90 / 60 / 180 | male | 0.25 | 7.2 × exp(0.48) | 11.6 |
| At rest | 30 | 60 / 60 / 180 | female | 0 | 0 | 0.0 |
| Upper limit | 25 | 180 / 60 / 180 | male | 1 | 16 × exp(1.92) | 109.1 |
| Estimated max | 30 | 150 / 55 / 192.6 | male | 95 / 137.6 | 30 × r × 0.64 × exp(1.92 × r) | 49.9 |

The nine numeric cases must agree at the displayed precision. With missing
sex, any missing reading or missing duration, expect no score. An unknown
sex code, non-positive duration, non-positive reserve or an average outside
the closed interval must be rejected. A measured zero is a valid observation.

## Windows and missing readings

Use D = 2028-03-06. Put basketball on D−27, the male run on D−6 and the male
cycle on D. The 7-day numerator is 50.1 + 60.8 = 110.9. The 28-day weekly
mean is (182.3 + 50.1 + 60.8) / 4 = 73.3. ACWR is 110.9 / 73.3 = **1.51**.

Add a 90-minute basketball session at RPE 8 on D without heart rate. Its
session-RPE is 720. TRIMP coverage becomes 2/3 over seven days and 3/4 over
28 days. Both TRIMP windows and their ratio are unavailable. If that entry
is on D−7 instead, the 7-day value remains 110.9, but the 28-day value and
ratio remain unavailable. With only the older complete basketball session,
a quiet week has no sessions and a zero numerator. With no baseline the
ratio is undefined.

For a separate female account, put the run on D−7 and the cycle on D.
Acute is 67.7, chronic is (59.5 + 67.7) / 4 = 31.8 and ACWR is **2.13**.
At RPE 5 and 6 respectively the session-RPE figures are 180, 120 and **1.50**.
