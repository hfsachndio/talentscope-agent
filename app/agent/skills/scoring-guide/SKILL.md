---
name: scoring-guide
description: How TalentScope rubrics and 0-5 evidence scores work, including weights, must/nice/red-flag criteria and how the 0-100 overall score is computed. Read before building or revising a rubric.
---

# Scoring guide

## Rubric shape
- 5-8 criteria. 3-5 **must**, 1-3 **nice**, at most 2 **red_flag**.
- Weight 1-5: 5 = the role fails without it; 3 = clearly important; 1 = tie-breaker.
- Every criterion is observable in a CV. "Passionate", "culture fit", "rockstar" are not criteria.
- Each criterion lists 2-4 **signals** — concrete evidence in the role's own terms, e.g.
  "owned the month-end close", "charge nurse on a 20-bed ICU", "net revenue retention 115%",
  "quantified impact (%, $, volumes)".

## Evidence scale (per criterion)
| score | meaning |
| 0 | no evidence |
| 1 | weak or indirect (mentioned in a skills list only) |
| 2 | some evidence, limited depth or recency |
| 3 | solid: used professionally, with context |
| 4 | strong: led/owned it, recent, with outcomes |
| 5 | exceptional: quantified impact, scale, or recognised expertise |

## Overall score (computed in code, not by the model)
overall = 100 × Σ(weight × score) / Σ(weight × 5) over must + nice criteria,
minus 6 points per weight unit of any red_flag criterion scored ≥ 3, floored at 0.
A missing must-have (score ≤ 1 on a weight ≥ 4 must) caps the recommendation at "maybe".

## Recommendation bands
strong_yes ≥ 80 · yes 65-79 · maybe 40-64 · no < 40 (all 2s = 40: related work everywhere is worth a look)
