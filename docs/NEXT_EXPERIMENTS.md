# Phase 5 proposal — receipt edit detection

**Status:** Plan approved. The fold audit and [matched development baselines](#matched-development-baselines) are complete. The [full-cohort TruFor comparison](#full-cohort-trufor-result) is complete for the receipt splits; XFUND remains unscored. A [dense mask-supervised detector](#dense-mask-supervised-detector) lifts CORD/SROIE AUROC to about 0.80 but misses most review targets. Three follow-ups on it are recorded: a [TruFor ensemble](#trufor-ensemble) (negative), a [112 px stride](#dense-detector-at-a-112-px-stride) (3.8× faster, −0.057 test AUROC) and [int8 inference](#int8-dense-detector-at-a-112-px-stride-negative-pilot) (negative pilot). The [closing summary](#where-phase-5-and-6-leave-the-project) lists what is settled and what is still open. The remaining model families, generator shifts, and expanded stress evaluation await their run approvals. The [current model card](MODEL_CARD.md), [course requirements](REQUIREMENTS.md), and [independent audit](SINGLE_IMAGE_INDEPENDENT_AUDIT.md) are the starting evidence.

## Data roles and exposure

Audit all 2,617 byte-deduplicated AIForge-Doc v2 receipt pairs. Reuse the existing connected-source groups, check exact and decoded hashes across roles, and keep each original, edit, recapture, and derived image in one lineage. The current containment audit yields the following provisional roster. [Saved containment audit](../results/receipt-protocol-v1-contained/audit.json)

| Cohort | Paired inputs | Proposed role |
| --- | ---: | --- |
| Historical CORD/SROIE train, calibration, and development | 930 | Five-fold cross-validation by lineage, with calibration and candidate selection inside each outer training partition |
| Historical CORD/SROIE test | 221 | Reserved for scoring after the final lock. Previously inspected, so report as retrospective. |
| Historical WildReceipt | 1,336 | Reserved corpus-shift evaluation. Previously inspected. |
| AIForge-Doc v2 quarantined receipt pairs | 130 | Exclude from fitting and evaluation under the current audit |
| Previously excluded XFUND forms | 418 | Reserved category-and-corpus shift. Previously inspected. [Form audit](../results/receipt-xfund-v1/audit.json) |
| Fresh rights-cleared receipts | Pending | Untouched, source-disjoint confirmation after the final lock |

Putting all 2,617 receipt pairs into the training folds would reuse WildReceipt, the reserved test, and quarantined lineages. The proposed split uses all pairs for the eligibility audit and only the eligible development pairs for cross-validation. Fresh confirmation depends on authorized sources and completed overlap review. Until then, report retrospective comparisons and keep the fresh-test status pending. [Fresh-cohort intake protocol](FRESH_SHIFT_EVALUATION.md)

Assign outer folds by group with corpus and label balance, freeze the assignments and seed list before training, and use inner group splits for early stopping, hyperparameters, and calibration. Each outer fold emits predictions once. Use development results to fix the final recipe and a separate development calibration partition for the final refit. Publish aggregate counts and hashes while keeping the identity crosswalk private.

## Experiments and order

1. **Establish comparable controls.** Replay the frozen residual detector on the existing eligible historical cohorts using verified saved outputs when available. For cross-validation, refit its original recipe on the same allowable folds used by the new candidates. Add a bounded discrete cosine transform (DCT) block-statistics and error level analysis (ELA) baseline with fold-local preprocessing and regularized logistic regression. Audit JPEG history and corpus confounding. Label baselines without valid pixel predictions as document-only.
2. **Complete the native TruFor comparison.** Inventory existing scores and completion records with read-only access after approval. Verify the official checkpoint and preprocessing, one completed prediction per eligible input, matching manifests, and a complete calibration role. Resume missing scores into a new private run directory if needed. Compare TruFor's official document score, native mask, and resource cost on the full eligible historical roles. Predeclare how failures affect coverage and report comparisons on the shared successfully scored subset alongside coverage on the whole cohort. Treat the size-capped panel as pilot evidence. Report upstream pretraining overlap as unknown where it cannot be audited. [TruFor paper](https://openaccess.thecvf.com/content/CVPR2023/html/Guillaro_TruFor_Leveraging_All-Round_Clues_for_Trustworthy_Image_Forgery_Detection_and_CVPR_2023_paper.html) · [Tracked recalculation](../results/receipt-verification-v1/recomputed.json)
3. **Train a whole-receipt multiple-instance learning model.** Use the same tiling at train and inference time. Build negative bags from complete genuine receipts and add matched untouched regions as hard negatives in the training folds. Use masks only for training supervision. Compare top-k pooling with the existing pooling rule on identical folds. Tune k, tile budget, and hard-negative sampling on inner splits. Record per-seed variation and CPU cost alongside paired differences.
4. **Train a mask-supervised segmenter.** Pilot a compact U-Net and a MobileNet-UNet using genuine zero masks and aligned edit masks on eligible training pairs. Freeze raster transforms, loss, inference stitching, and the mask cutoff using development only. Use the maximum pixel score for document ranking. Report pixel IoU and F1 by edit size, and report false-positive mask area on genuine receipts. Choose the lighter architecture for the full fold matrix unless inner development shows a clear advantage for the larger one.
5. **Add a controlled generator shift.** On authorized CORD, SROIE, and WildReceipt inputs, create paired localized edits and aligned masks. Log generator version, seed, source hash and lineage, target region, and the postprocessing applied to both versions. Keep original and edited export settings matched, and include sham re-encodes to detect export shortcuts. Synthetic CORD/SROIE training examples come only from the current training partition. Synthetic WildReceipt inputs remain a separate evaluation stratum and contribute zero training or calibration inputs. This measures generator transfer within named corpora. Reserve claims about physical acquisition for separately collected evidence. [AIForge-Doc v2 dataset and license](https://huggingface.co/datasets/Scam-AI/AIForge-Doc-v2#licence)
6. **Run a larger paired stress evaluation.** Predeclare at least 200 eligible pairs from the reserved evaluation population, favor distinct lineages, and record both the pair and group counts. Apply the same seeded transformations to both pair members and transform masks in the same coordinate frame. Freeze condition severities and the rule for occluded edits before scoring. Report clean-to-condition deltas, failed inputs, and cohort-specific outcomes at the original locked thresholds.

## Calibration and decisions

- Fit thresholds using genuine examples from the reserved calibration role. Report recall and achieved FPR at nominal 1% and 5% targets, with score ties, denominator sizes, and threshold resolution. Report AUROC, AP, and standardized pAUC up to 5% FPR. Keep an evaluation-set ROC interpolation clearly separate from the frozen operating point.
- Use paired source-group bootstrap intervals for method comparisons and clean-to-stress differences. Report uncertainty from fitting separately across seeds. Include a sensitivity analysis that resamples calibration groups and refits cutoffs, especially in the low-FPR tail.
- Compare a pooled threshold with domain thresholds only where labeled development-side calibration exists for that domain and its lineage is disjoint from evaluation. Otherwise apply the locked pooled threshold and report transfer. A split-conformal genuine-score cutoff is an exploratory baseline. Its operating guarantee depends on exchangeability, so assess realized FPR under shift instead of assuming the guarantee transfers.
- Write the final lock before scoring reserved cohorts. Record the manifest and cohort hashes, exclusions, checkpoint and calibration hashes, code revision, preprocessing, thresholds, seeds, and failure policy. Separate inference from evaluation so predictions are saved before labels or masks are opened. The current TruFor runner reads masks while scoring, so this separation is part of the implementation gate for fresh confirmation. Report queue workload, edit recall including deferrals, false flags, and CPU latency against the [existing requirements](REQUIREMENTS.md).
- If rankings stay near chance and operating points still miss review targets, update the README, model card, and research report as a negative-results study backed by verified evidence. If confidence intervals are wide, describe the uncertainty. If a candidate improves ranking, report that gain separately from any claim about operational readiness.

## Expected cost and approval gates

Ranges below are planning estimates for the existing Windows CPU. Re-estimate elapsed time, peak RAM, and output size after pilots. The saved residual fit and latency records are useful checks on the current environment, while whole-receipt and segmentation workloads need fresh timing. [Saved residual fit](../results/receipt-study-v1/residual-42/fit.json) · [Saved CPU benchmark](../results/receipt-pareto-v1/summary.json)

| Work block | Estimated CPU wall time | Resource or decision gate |
| --- | ---: | --- |
| Manifest audit, fold lock, and small local timing checks | 5–10 min for a smoke run, then 15–60 min for a full audit | Measure alias checking and disk use before expanding |
| DCT/ELA and matched residual controls | 1–4 h | Cache feature summaries rather than transformed copies |
| Native full-cohort TruFor | Roughly 9.5 h of inference at the historical panel median, before full-resolution overhead | The scale estimate is 4,640 historical images × about 7.35 seconds per image. The panel used size caps and the full run may take longer. Confirm completed rows and time a resolution-stratified pilot before booking the remaining CPU time. [Independent audit](SINGLE_IMAGE_INDEPENDENT_AUDIT.md) |
| Whole-receipt MIL and dense-mask models | 4–16 h per candidate for the fold matrix as an initial budget | Run small fold pilots first and report maximum supported raster, peak RAM, and fit-throughput estimates |
| Generator-shift and expanded stress evaluation | 2–8 h excluding model refits | Measure generated output size on a pilot, stream transforms where possible, and confirm source rights |
| Fresh confirmation | Pending cohort availability | Schedule only once rights, lineages, and the locked protocol are verified |

Use local data and checkpoints when available. Approved runs write new outputs beneath `runs/`; prior files in `data/` and `artifacts/` stay read-only. Keep images, masks, credentials, and model weights out of version control. Request approval before any individual run expected to exceed about ten minutes, any download over 1 GB, or any paid compute. The first implementation milestone, after approval, is the fold and lineage audit, the scoring contract, and small smoke checks. Larger runs get separate time and disk estimates before execution.

## Fold audit and blind scoring workflow

Use the existing contained receipt manifest. Supply the reserved XFUND manifest and its image root together when auditing cross-cohort overlap. The fold command reads source images and writes private assignment and digest tables and an aggregate JSON lock to a fresh directory. It assigns the largest connected groups first, prioritizes corpus coverage, and balances document counts with seeded tie-breaking. Development pairs receive an outer role once and a grouped fit, calibration, or inner validation role within each remaining fold. The final fit preserves the historical development calibration partition. Reserved and quarantined cohorts stay out of all outer folds.

```sh
python -m research.receipt.folds artifacts/receipt-protocol-v1-contained/manifest.csv data/aiforge/assets runs/receipt-folds --forms artifacts/receipt-xfund-v1/manifest.csv --forms-root AIForge-Doc-v2.0
```

The approved run checked 2,617 receipt pairs and 418 XFUND pairs and passed the encoded and decoded duplicate checks. Each of the five outer folds held out 186 development pairs, and every development pair was held out exactly once. Historical test, WildReceipt, XFUND, and quarantined pairs stayed outside all outer folds. Near-duplicate review comes from the original containment process. The individual assignments and image hashes stay in the private run directory. [Aggregate fold lock](../results/receipt-group-folds-v1/fold_lock.json) · [Independent verification](../results/receipt-group-folds-v1/verification.json)

For a scoring run, the evaluation custodian prepares a private `score_id,sample_id` CSV and a blind `score_id,image_sha256` CSV for one held-out role. Generate independent random opaque IDs as lowercase hexadecimal UUIDs. Stage unchanged copies of the encoded images as `<score_id>.image` in a private directory. Only provide the scorer the blind CSV, staged images, and the frozen run configuration. Keep original filenames, the crosswalk, labels, and masks with the evaluation custodian.

The lock command verifies that every selected input corresponds to the audited cohort and binds the fold lock, checkpoint, calibration, score cutoffs, and private crosswalk. Use the full Git revision and the genuine-development calibration cutoffs. The lock and seal commands print SHA-256 digests. Record those digests separately so verification can detect changes to the outputs. Replace the capitalized placeholders below with the values printed by the commands or recorded at calibration.

```sh
python -m research.receipt.scoring_contract lock runs/roster.csv runs/private-crosswalk.csv runs/receipt-folds/fold_lock.json runs/model.pth runs/calibration.csv runs/run-lock.json --fold final --cohort test --revision FULL_GIT_REVISION --preprocessing "frozen run preprocessing" --threshold-1 CUTOFF_1 --threshold-5 CUTOFF_5
python -m research.receipt.scoring_contract check-images runs/roster.csv runs/blind-images runs/run-lock.json LOCK_SHA256
python -m research.receipt.scoring_contract seal runs/roster.csv runs/predictions.csv runs/run-lock.json LOCK_SHA256 runs/prediction-seal.json
python -m research.receipt.scoring_contract verify runs/roster.csv runs/predictions.csv runs/run-lock.json LOCK_SHA256 runs/prediction-seal.json SEAL_SHA256 runs/private-crosswalk.csv
```

Scorers emit `score_id,status,score` for every input. A row with status `ok` carries a finite score. Rows with `unsupported` or `failed` carry an empty score and remain in coverage denominators. Seal predictions before joining the verified crosswalk to evaluation truth. Model integration and fresh-cohort enrollment are subsequent work.

## Matched development baselines

The fixed DCT and ELA controls used grayscale images with a bounded long side, pooled block DCT statistics and JPEG recompression residuals respectively, and fold-local standardization and logistic regression. Residual controls refit the historical three-epoch recipe on the same fit partitions for seeds 17, 42, and 71. Calibration used its own groups. Scoring used image bytes and sealed opaque-ID predictions before computing holdout metrics. [Run lock](../results/receipt-next-baselines-v1/run_lock.json) · [Verified summary](../results/receipt-next-baselines-v1/summary.json)

| Model | Mean fold AUROC (95% group bootstrap interval) | Recall / FPR at nominal 1% | Recall / FPR at nominal 5% |
| --- | ---: | ---: | ---: |
| DCT | 0.5172 (0.5142 to 0.5220) | 0.75% / 0.86% | 6.24% / 5.81% |
| ELA | 0.5145 (0.5083 to 0.5225) | 1.83% / 1.94% | 5.38% / 5.70% |
| Residual, mean over three seeds | 0.5187 (0.5159 to 0.5223) | 1.15% / 1.11% | 5.56% / 4.98% |

These values cover the 1,860 historical development images. The paired AUROC differences against the residual mean were −0.0015 for DCT (95% interval −0.0063 to +0.0039) and −0.0042 for ELA (−0.0122 to +0.0040). Both intervals span zero. The bootstrap is conditional on the fitted models and evaluates matched source-group draws within folds. Standardized partial AUROC up to 5% FPR was about 0.50 for all three controls. The low observed recall leaves the review target unmet. [Aggregate and per-fold metrics](../results/receipt-next-baselines-v1/summary.json) · [Review requirements](REQUIREMENTS.md)

Every evaluated file was encoded as PNG, so this run provides no comparison of source JPEG quantization tables. Earlier compression history remains unknown. The experiment took about 48 minutes on the local CPU. The verifier checked all 25 seals and recomputed the fold metrics. Historical test, WildReceipt, XFUND, and quarantined pairs stayed outside this run. [Verification record](../results/receipt-next-baselines-v1/verification.json)

## Native TruFor timing pilot

The audit found 30 historical calibration rows without a completion provenance record and zero verified reusable full-cohort rows. The official checkpoint and pinned dependency hashes matched the saved provenance. [Planning record](../results/receipt-trufor-native-timing-v1/planning.json) · [TruFor provenance](../results/trufor-upstream/provenance.json)

The four-thread CPU pilot timed one midpoint image in each pixel-count band, using the midpoint XFUND image for the XFUND-sized band. Each sample ran in a fresh process. The 4.19-megapixel sample completed in 77.1 seconds of inference and peaked at 7.58 GiB of process working set. The 8.70-megapixel XFUND sample and the 12.19-megapixel receipt each hit a 120-second wall-clock cap, which includes model initialization. These entries are censored, and the pilot reports timings only. [Pilot JSON](../results/receipt-trufor-native-timing-v1/pilot.json)

A planning scenario assigns the measured point time to each completed band and 110 seconds of inference per image to the two censored bands. That comes to about 37 CPU hours across the 4,640 images, including about 26 hours for XFUND. The scenario leaves the actual runtime and memory requirement of the largest bands open. The receipt splits have since been scored in full; see the next section. [Scenario calculation](../results/receipt-trufor-native-timing-v1/planning.json)

## Full-cohort TruFor result

All 3,804 receipts in the calibration, validation, test and WildReceipt splits were scored with the pinned official checkpoint at native resolution. The local four-thread CPU scored the 3,694 receipts up to 4.2 megapixels in about 10 hours, peaking at 10.4 GiB. The 110 larger receipts (5.6 to 12.2 megapixels) did not fit in 16 GB, so a Colab NVIDIA L4 resumed the same score files and scored them; two fell back to CPU there. Each split's provenance records the device and how many rows came from the earlier run. The cutoff was fit on calibration only, and each evaluation split was scored once.

| Split | Documents | AUROC [95% CI] | Paired Δ vs residual-42 [95% CI] |
| --- | --- | --- | --- |
| Validation | 400 | 0.512 [0.498, 0.525] | −0.001 [−0.017, 0.014] |
| Test | 442 | 0.505 [0.496, 0.513] | −0.009 [−0.021, 0.001] |
| WildReceipt | 2,672 | 0.819 [0.805, 0.832] | +0.318 [0.304, 0.331] |

Intervals come from 1,000 bootstrap draws over source groups, so each edited receipt is resampled with its original.

TruFor matches residual-42 at chance on the in-distribution splits and wins on edited/original pairs only 41% (validation) and 38% (test) of the time, counting ties as half. On WildReceipt it ranks edits well (85% of pairs) and localizes them better (native mask IoU 0.41 against 0.12 to 0.14 in-distribution). Its calibration cutoff does not transfer: at that cutoff it flags 0.4% of WildReceipt edits with no false flags, so a deployed threshold would need WildReceipt-like calibration. Why the shifted corpus is easier is not established; edit size, image source and compression history are candidates to check before reading it as robustness. XFUND remains unscored. [Metrics and provenance](../results/trufor-full-v1/)

## Dense mask-supervised detector

**Why.** Every edited receipt matches its original pixel for pixel outside the edit mask, and the edits are small: a median of 0.4% of a CORD receipt and 1.4% of an SROIE one. The masks therefore give exact tile labels. Residual-42 used one fixed-grid positive tile per edited receipt (585 in all), three epochs, and an input that sharpens the image rather than isolating noise. That leaves very little edit signal to learn from.

**Recipe** (`research/receipt/dense.py`). For each of the 585 training pairs, cut 12 tiles of 112 px around random edit pixels with up to 36 px of jitter, keeping tiles that hold enough of the mask. Pair each with the same box from the untouched original and with one random box from the original. That gives 21,051 tiles, a third of them edited. The network is the same ImageNet-initialized MobileNetV3-Small with 927,585 parameters. It reads a high-pass residual (image minus a 5×5 box blur, scaled by 4) and max-pools spatially, so a small edit is not averaged away. Training runs six epochs with a one-cycle schedule, flips and 90° rotations, and class-weighted BCE. Inference scores 112 px tiles at a 56 px stride and averages the top three. Platt scaling and the nominal 5% cutoff are fit on each seed's calibration scores.

**Protocol.** The recipe was fixed after one single-seed pilot on the validation split, which reached 0.797 AUROC. Seeds 17, 42 and 71 were trained on the train split and scored on calibration and validation. A lock recorded the recipe, code and three checkpoint digests before the reserved test and WildReceipt splits were scored, once each. The scorer refuses reserved splits without a matching lock. Both reserved splits had been inspected in earlier phases, so these are retrospective comparisons. The full run took about 2.5 hours on the local CPU. [Lock](../results/receipt-dense-v1/lock.json) · [Summary](../results/receipt-dense-v1/summary.json)

| Split | Documents | AUROC, mean ± SD over seeds | Seed 42 AUROC [95% CI] | Seed 42 paired Δ vs residual-42 [95% CI] |
| --- | ---: | ---: | ---: | ---: |
| Validation | 400 | 0.793 ± 0.011 | 0.781 [0.748, 0.817] | +0.268 [0.236, 0.302] |
| Test | 442 | 0.806 ± 0.007 | 0.798 [0.765, 0.831] | +0.285 [0.251, 0.317] |
| WildReceipt | 2,672 | 0.565 ± 0.003 | 0.561 [0.553, 0.568] | +0.060 [0.052, 0.067] |

Intervals come from 1,000 bootstrap draws over source groups. At the nominal 5% cutoff the test split gives 36% recall at 5.0% FPR (seed means). The top tile touches the edit on 68% of edited test receipts.

**Against the ranked targets** (seed means; routing uses the existing 0.55 confidence gate and the recalibrated 5% cutoff):

| Target | Residual-42 | Dense | Status |
| --- | ---: | ---: | --- |
| WildReceipt priority recall ≥ 90% | 0% | 7.2% | Missed |
| WildReceipt macro F1 ≥ 0.75 | 0.486 | 0.501 | Missed |
| Development coverage ≥ 50% | 0% | 86.6% | **Met** (was missed) |
| Development accepted error ≤ 10% | undefined | 27.0% | Missed |
| Reviews per 1,000 at 1% prevalence ≤ 100 | 105.15 | 53.4 | **Met** (was missed) |
| WildReceipt ECE ≤ 0.10 | 0.0106 | 0.155 | Missed (was met) |
| Development CPU median ≤ 100 ms | 156 ms | 551 ms | Missed |
| Parameters ≤ 25 million | 927,585 | 927,585 | Met |

Three of eight targets are met, up from two. Coverage and queue load now pass because the model is confident about many receipts and its cutoff holds near 5% FPR. The low ECE of residual-42 came from predicting about 0.5 for everything. The dense model's probabilities are informative in-domain (development ECE 0.052) but overconfident on WildReceipt. The latency was measured per receipt during scoring with eight threads, not with the controlled batch-one benchmark used for residual-42. Overlapping tiles quadruple the work, so a coarser stride or a lighter network is the obvious next trade-off.

**What it does not show.** The gain is in-domain. On WildReceipt the dense model improves only slightly, while pretrained TruFor reaches 0.819, so the two models pick up different evidence. No augmentation targets compression or blur, and the stress suite was not rerun. The deployed demo still uses residual-42.

## TruFor ensemble

**Question.** Dense ranks CORD/SROIE edits well (0.806) and TruFor ranks WildReceipt edits well (0.819). Does combining their scores keep both strengths?

**Recipe** (`research/receipt/ensemble.py`, fixed before any split was evaluated). Map TruFor's saved sigmoid back to a logit and standardize each model's logit with the mean and SD of its own calibration scores. The primary ensemble is the equal-weight mean of the two standardized logits. It has no fitted weights: the calibration split is CORD/SROIE only, where TruFor is at chance, so a fitted combiner would learn to ignore it. A logistic stack fitted on calibration is reported as a comparator. Each of the three dense seeds is combined with the same TruFor scores.

**Cohort.** TruFor's 110 largest images (5.6–12.2 megapixels) were scored on a hosted GPU and only their aggregates were kept. Too large to rescore on the local CPU, their source groups are dropped from every split: 270 calibration, 368 validation, 398 test and 2,656 WildReceipt receipts remain. All four models are compared on that same subset. Validation was evaluated first; a lock recorded the code and input digests before test and WildReceipt were scored once. [Lock](../results/receipt-ensemble-v1/lock.json) · [Validation](../results/receipt-ensemble-v1/validation.json) · [Held-out](../results/receipt-ensemble-v1/held-out.json)

| Split | Equal-weight mean | Fitted stack | Dense alone | TruFor alone |
| --- | ---: | ---: | ---: | ---: |
| Validation | 0.698 ± 0.004 | 0.777 ± 0.009 | 0.778 ± 0.009 | 0.515 |
| Test | 0.680 ± 0.006 | 0.781 ± 0.004 | 0.781 ± 0.005 | 0.506 |
| WildReceipt | 0.739 ± 0.010 | 0.537 ± 0.006 | 0.563 ± 0.003 | 0.819 |

AUROC, mean ± SD over the three dense seeds. For seed 42 the equal-weight mean is 0.104 below dense on test (95% CI −0.124 to −0.083) and 0.086 below TruFor on WildReceipt (−0.094 to −0.077), from 1,000 source-group bootstrap draws.

**Result: negative.** The equal-weight mean lands between its two parts in both cohorts, worse than the better single model in each. The fitted stack puts a weight of about −0.1 on TruFor, so it reproduces dense. Keeping the dropped groups and scoring them with dense alone does not change the picture (equal-weight test AUROC 0.712–0.727). No target moves: at the nominal 5% cutoff, fitted on CORD/SROIE calibration scores, the equal-weight mean catches 2.1% of WildReceipt edits, and its WildReceipt ECE is 0.185.

**What it shows.** Each model's evidence holds only on its own kind of receipt, and the CORD/SROIE calibration data cannot tell the ensemble which kind it is looking at. Without some labelled receipts from the shifted corpus, neither a combination weight nor a usable cutoff can be set for it. A corpus-aware router, or a small labelled WildReceipt calibration slice (which would end its use as an untouched test), is the prerequisite for any further ensembling.

## Dense detector at a 112 px stride

**Question.** The dense detector misses the 100 ms CPU target at 551 ms, mostly because its 56 px stride makes tiles overlap fourfold. How much accuracy does a non-overlapping 112 px stride cost?

**Method** (`research/receipt/dense_stride.py`). The three locked receipt-dense-v1 checkpoints were rescored unchanged, using the same high-pass input, top-3 tile mean and calibration; only the stride changed. A median CORD/SROIE receipt needs 96 tiles instead of about 4× as many. The stride was fixed in advance. A seed-42 validation pilot came first; then all calibration and validation splits were scored, a lock recorded the stride, code and checkpoints, and test and WildReceipt were scored once. The full rescoring took 23 minutes on the local CPU. [Lock](../results/receipt-dense-stride112-v1/lock.json) · [Summary](../results/receipt-dense-stride112-v1/summary.json) · [Paired vs 56 px](../results/receipt-dense-stride112-v1/vs_stride56.json)

| Split | AUROC, 56 px | AUROC, 112 px | Paired Δ per seed (17 / 42 / 71) | Median ms, 56 → 112 px |
| --- | ---: | ---: | ---: | ---: |
| Validation | 0.793 ± 0.011 | 0.757 ± 0.003 | −0.044 / −0.024 / −0.041 | 551 → 144 |
| Test | 0.806 ± 0.007 | 0.749 ± 0.006 | −0.053 / −0.055 / −0.064 | 583 → 157 |
| WildReceipt | 0.565 ± 0.003 | 0.558 ± 0.004 | −0.007 / −0.008 / −0.004 | 110 → 46 |

Seed means ± SD. All three test differences have 95% source-group bootstrap intervals below zero; latency is per receipt, including image decoding, with eight threads.

**Against the targets.** Still three of eight. Development median latency falls to 144 ms, which still misses 100 ms. Development coverage (80.2%) and reviews per 1,000 (55.6) still pass. WildReceipt ECE improves from 0.155 to 0.103, just short of the 0.10 limit. WildReceipt priority recall rises from 7.2% to 10.1%, but only because the fixed cutoff now flags more WildReceipt receipts (5.6% FPR instead of 3.3%).

**Reading.** A 3.8× speed-up costs about 0.057 test AUROC: overlapping tiles matter because small edits often straddle a tile boundary. The p95 latency is dominated by a few very large receipts. Reaching 100 ms would need a further cut; [int8 inference](#int8-dense-detector-at-a-112-px-stride-negative-pilot), tried next, does not provide it. The 56 px stride stays the reported dense configuration.

## Int8 dense detector at a 112 px stride (negative pilot)

**Question.** At a 112 px stride the dense detector still takes 144 ms per development receipt. Can int8 inference bring it under 100 ms without losing accuracy?

**Method** (`research/receipt/dense_int8.py`). The seed-42 receipt-dense-v1 checkpoint was rescored on the seed-42 validation split at a 112 px stride, in three modes run back to back under the same load:

- `fp32` is the plain stride-112 scorer, re-timed.
- `frozen` uses the same fp32 features, traced and frozen. It is a lossless control.
- `int8` statically quantizes the MobileNetV3 features with FX graph mode on the oneDNN engine (the only quantized engine in this CPU build). Activation ranges come from 32 tiles each from the first 32 calibration receipts.

The high-pass input and the max-pooled head stay in fp32. So do the first two feature blocks: quantizing everything dropped the correlation with fp32 logits on calibration tiles to 0.59, and keeping blocks 0–1 in fp32 raised it to 0.93. In a bare benchmark on 256-tile batches, int8 ran the features 1.7× faster than fp32. Reserved splits were not scored. [Pilot](../results/receipt-dense-int8-v1/validation.json)

| Mode | AUROC | Logit correlation | Median ms | p90 ms | Same top tile |
| --- | ---: | ---: | ---: | ---: | ---: |
| fp32 | 0.756 | 1.000 | 162 | 547 | 100% |
| frozen | 0.756 | 1.000 | 149 | 559 | 100% |
| int8 | 0.740 | 0.964 | 142 | 526 | 64% |

Logit correlation is measured against the locked stride-112 scores. Latency is per receipt, including image decoding, with eight threads.

**Reading.** Int8 costs 0.016 validation AUROC and moves the top tile on about a third of receipts. It saves only 12% at the median. The network takes about 79% of the time per receipt and decoding about 20%, but a median receipt has about 100 tiles, and at that batch size the oneDNN quantized kernels gain little. Freezing the fp32 graph is the only lossless gain, about 8%. Neither mode reaches 100 ms, so int8 is not adopted. The remaining latency option is a smaller or distilled backbone, which needs new training.

## Where Phase 5 and 6 leave the project

| Question | Answer | Evidence |
| --- | --- | --- |
| Does the frozen residual-42 detector work? | No. AUROC 0.50–0.51 on every cohort, 2 of 8 targets met. | [Model card](MODEL_CARD.md) |
| Does a strong pretrained forensic model do better? | Not in-domain (TruFor 0.505 test AUROC). On WildReceipt it reaches 0.819, but its calibrated cutoff catches 0.4% of edits. | [Full-cohort TruFor](#full-cohort-trufor-result) |
| Can the same small network learn the edits? | Yes, in-domain. Dense mask supervision reaches 0.806 ± 0.007 test AUROC over three seeds and meets 3 of 8 targets. WildReceipt stays at 0.565. | [Dense detector](#dense-mask-supervised-detector) |
| Does combining dense and TruFor keep both strengths? | No. Without labelled shifted-corpus receipts, the combination cannot tell which model to trust. | [TruFor ensemble](#trufor-ensemble) |
| Can the dense detector meet the 100 ms CPU target? | Not yet. A 112 px stride gives 144 ms at −0.057 test AUROC. Int8 saves only 12% more and costs 0.016 AUROC. | [Stride 112](#dense-detector-at-a-112-px-stride) · [Int8](#int8-dense-detector-at-a-112-px-stride-negative-pilot) |

**Still open.** Five things remain:

- **XFUND:** TruFor has not scored it.
- **Fresh confirmation:** no fresh source-disjoint cohort has been collected.
- **Shift-aware calibration:** it needs a labelled slice of the shifted corpus.
- **Lighter dense detector:** a smaller or distilled dense backbone needs new training.
- **Planned families still untried:** whole-receipt MIL, the U-Net segmenters, the generator-shift study and the expanded stress suite (items 3–6 above).

The deployed studio and the frozen policy still use residual-42. None of these results changes that.
