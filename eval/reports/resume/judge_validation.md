# Judge validation: resume

Labeled pairs used: 30 (skipped unlabeled: 0). You said parity = yes for 29 and no for 1.

> **WARNING: your labels are one-sided (29 yes / 1 no).** Precision, recall, F1 and kappa are not meaningful with so few examples of one class (accuracy here just equals the share of pairs on which you and the judge agree). Re-run `eval.make_label_sheet` (it now samples across the judge's score range), label with the strict rule in its docstring, and fill human_score for every pair.

Parity rule used: overall >= 8, every dimension >= 6, judge flag required.

| metric | value |
|---|---|
| tp | 1 |
| tn | 1 |
| fp | 0 |
| fn | 28 |
| accuracy | 0.067 |
| precision | 1.000 |
| recall | 0.034 |
| f1 | 0.067 |
| kappa | 0.002 |
| spearman(SSIM, judge overall) over all attempts | 0.536 (n=57) |

## Which parity rule agrees best with your labels?

| judge flag required | overall >= | accuracy | precision | recall | kappa |
|---|---|---|---|---|---|
| yes | 6 | 0.07 | 1.00 | 0.03 | 0.00 |
| yes | 7 | 0.07 | 1.00 | 0.03 | 0.00 |
| yes | 8 | 0.07 | 1.00 | 0.03 | 0.00 |
| yes | 9 | 0.07 | 1.00 | 0.03 | 0.00 |
| no | 6 | 0.63 | 1.00 | 0.62 | 0.10 |
| no | 7 | 0.63 | 1.00 | 0.62 | 0.10 |
| no | 8 | 0.40 | 1.00 | 0.38 | 0.04 |
| no | 9 | 0.07 | 1.00 | 0.03 | 0.00 |

Choosing a rule from the same labels you evaluate on flatters it. Pick the rule, then confirm it on a fresh labeled set.


Precision = when the judge says parity, how often you agree. Recall = of the pages you accept, how many the judge accepts.
If precision is low the loop stops too early (judge too lenient); if recall is low it keeps refining pages that are fine.
