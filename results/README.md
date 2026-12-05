# Saved result evidence

These JSON files are byte-for-byte copies of the recorded research outputs. Subdirectory names identify the original runs. The original runs live under `artifacts/`, or under `runs/` for the Phase 5 and 6 runs (TruFor and dense onward). The one exception is the int8 pilot JSON, which holds aggregates computed from its local score files. The copies exclude images, checkpoints, manifests, and per-document CSVs. Some frozen metrics JSON includes ranked error examples with dataset identifiers.

| Evidence | Files |
| --- | --- |
| Training and development | [Fit](receipt-study-v1/residual-42/fit.json), [metrics](receipt-study-v1/residual-42/metrics.json), [containment audit](receipt-protocol-v1-contained/audit.json) |
| Frozen policy and historical tests | [Freeze](receipt-retrospective-v1/freeze.json), [in-domain test](receipt-retrospective-v1/test.json), [WildReceipt](receipt-retrospective-v1/shifted_test.json), [XFUND](receipt-xfund-v1/metrics.json) |
| Five-fold baselines | [Summary](receipt-next-baselines-v1/summary.json), [run lock](receipt-next-baselines-v1/run_lock.json), [verification](receipt-next-baselines-v1/verification.json), [fold lock](receipt-group-folds-v1/fold_lock.json) |
| External baseline: TruFor | Full cohort: [validation](trufor-full-v1/trufor-validation.metrics.json), [test](trufor-full-v1/trufor-test.metrics.json), [WildReceipt](trufor-full-v1/trufor-shifted_test.metrics.json), provenance files alongside; [upstream digests](trufor-upstream/provenance.json) |
| Dense mask-supervised detector | [Lock](receipt-dense-v1/lock.json), [summary](receipt-dense-v1/summary.json), per-seed fits ([17](receipt-dense-v1/fit-seed-17.json), [42](receipt-dense-v1/fit-seed-42.json), [71](receipt-dense-v1/fit-seed-71.json)) |
| Dense + TruFor ensemble (negative) | [Lock](receipt-ensemble-v1/lock.json), [validation](receipt-ensemble-v1/validation.json), [held-out](receipt-ensemble-v1/held-out.json) |
| Dense at a 112 px stride | [Lock](receipt-dense-stride112-v1/lock.json), [summary](receipt-dense-stride112-v1/summary.json), [paired vs 56 px](receipt-dense-stride112-v1/vs_stride56.json) |
| Dense int8 pilot (negative) | [Validation pilot](receipt-dense-int8-v1/validation.json) |
| Follow-up experiments | [Ablations](receipt-ablations-v1/summary.json), [Pareto](receipt-pareto-v1/summary.json), [stress](receipt-residual-stress-v1/summary.json), [attribution](receipt-explain-v1/summary.json), [independent recomputation](receipt-verification-v1/recomputed.json) |

The following documented output paths were absent from the workspace:

- `artifacts/phase-f/v1/results.json` requires the independent physical-capture evaluation. No result was available to copy.
- `artifacts/receipt-verification-repeat/recomputed.json`, `artifacts/receipt-verification-repeat/training.json`, and `artifacts/receipt-verification-repeat/export.json` are destinations for optional reruns. The corresponding original records are in [receipt-verification-v1](receipt-verification-v1).

The [reproduction guide](../docs/SINGLE_IMAGE_REPRODUCTION.md) describes the private inputs and the commands for a new run. The checked-in frontend export retains its original source provenance.
