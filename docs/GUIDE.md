# ForgeryLens project guide

This guide explains the whole project in one place: what was asked, what was found, how the repository is organized, how to run and reproduce it, and where every piece of evidence lives. It links to the detailed records rather than repeating them. Status as of 6 December 2026.

> **In one paragraph.** ForgeryLens asks whether a small CNN can tell an edited receipt from a genuine one using a single image. The frozen study model, a residual-enhanced MobileNetV3-Small, ranks receipts at chance on every cohort (AUROC about 0.51). A strong pretrained forensic model, TruFor, is also at chance on the same in-domain receipts, though it does well on one shifted corpus. Retraining the same small network on many mask-guided tiles (the **dense detector**) lifts in-domain AUROC to **0.806**. It still meets only 3 of 8 review targets and transfers weakly to the shifted corpus. Later attempts to combine it with TruFor or to make it fast enough for the latency target did not close that gap. Nothing here is fit for real reimbursement or fraud decisions.

## Contents

1. [The question](#1-the-question)
2. [Findings at a glance](#2-findings-at-a-glance)
3. [How the study was run](#3-how-the-study-was-run)
4. [Repository map](#4-repository-map)
5. [Setting up](#5-setting-up)
6. [Running the studio, API and demo](#6-running-the-studio-api-and-demo)
7. [Tests, lint and CI](#7-tests-lint-and-ci)
8. [Reproducing the experiments](#8-reproducing-the-experiments)
9. [Where the evidence lives](#9-where-the-evidence-lives)
10. [Adding a new experiment](#10-adding-a-new-experiment)
11. [Limitations and open work](#11-limitations-and-open-work)
12. [Licensing, privacy and authorship](#12-licensing-privacy-and-authorship)
13. [Glossary](#13-glossary)

## 1. The question

The modelled use case is a university finance office reviewing reimbursement claims. Could a model read one receipt image and move a suspicious claim earlier in a human reviewer's queue, without falsely flagging honest claimants? The study is not trying to decide payments or allege fraud. A flag is only a cue to check the receipt against transaction records.

Eight ranked targets were fixed in advance ([requirements](REQUIREMENTS.md)). The main ones:

- at least 90% of edits caught on the shifted corpus;
- at most 5% of genuine receipts flagged;
- at least 50% of receipts answered rather than deferred;
- a calibration error (ECE) of at most 0.10;
- a median CPU time of at most 100 ms per receipt.

The data is the [AIForge-Doc v2](https://huggingface.co/datasets/Scam-AI/AIForge-Doc-v2) receipt set. Each edited receipt comes with its untouched original and a pixel mask of the edit. CORD and SROIE receipts are used for fitting and in-domain testing. WildReceipt is a held-out corpus shift, and XFUND forms are a held-out category shift.

## 2. Findings at a glance

### Ranking (AUROC; 0.5 is chance)

| Model | CORD/SROIE development | CORD/SROIE test | WildReceipt shift | Record |
| --- | ---: | ---: | ---: | --- |
| Frozen residual-42 (study model) | 0.513 | 0.513 | 0.502 | [Model card](MODEL_CARD.md) |
| DCT / ELA hand-crafted baselines (five-fold) | 0.517 / 0.515 | — | — | [Baselines](NEXT_EXPERIMENTS.md#matched-development-baselines) |
| Pretrained TruFor (full cohort) | 0.512 | 0.505 | **0.819** | [TruFor](NEXT_EXPERIMENTS.md#full-cohort-trufor-result) |
| **Dense detector**, 56 px stride (3 seeds) | 0.793 ± 0.011 | **0.806 ± 0.007** | 0.565 ± 0.003 | [Dense](NEXT_EXPERIMENTS.md#dense-mask-supervised-detector) |
| Dense + TruFor, equal-weight ensemble* | 0.698 | 0.680 | 0.739 | [Ensemble](NEXT_EXPERIMENTS.md#trufor-ensemble) |
| Dense detector, 112 px stride (3 seeds) | 0.757 ± 0.003 | 0.749 ± 0.006 | 0.558 ± 0.004 | [Stride 112](NEXT_EXPERIMENTS.md#dense-detector-at-a-112-px-stride) |
| Dense detector, 112 px stride, int8 (seed-42 pilot) | 0.740 | not scored | not scored | [Int8](NEXT_EXPERIMENTS.md#int8-dense-detector-at-a-112-px-stride-negative-pilot) |

\*The ensemble was evaluated on the subset TruFor scored locally. There the dense model alone scored 0.778, 0.781 and 0.563, and TruFor alone 0.515, 0.506 and 0.819. XFUND was scored only by residual-42, at 0.501.

### Against the eight ranked targets

| Target | Residual-42 | Dense, 56 px | Dense, 112 px |
| --- | ---: | ---: | ---: |
| WildReceipt priority recall ≥ 90% | 0% | 7.2% | 10.1% |
| WildReceipt macro F1 ≥ 0.75 | 0.486 | 0.501 | 0.532 |
| Development coverage at the 0.55 gate ≥ 50% | 0% | **86.6%** | **80.2%** |
| Development accepted error ≤ 10% | undefined | 27.0% | 28.5% |
| Priority reviews per 1,000 claims ≤ 100 | 105.15 | **53.4** | **55.6** |
| WildReceipt ECE ≤ 0.10 | **0.011** | 0.155 | 0.103 |
| Development CPU median ≤ 100 ms | 156 ms | 551 ms | 144 ms |
| Parameters ≤ 25 million | **0.93M** | **0.93M** | **0.93M** |
| **Targets met** | **2** | **3** | **3** |

Bold marks a met target. Dense values are means over seeds 17, 42 and 71, each recalibrated on its own calibration scores.

### What the findings mean

- **The task is hard, not just the model.** A much larger pretrained forensic model is also at chance in-domain. The study model's low ECE only reflects that it predicts about 0.5 for everything.
- **Training signal was the bottleneck.** The masks give exact tile labels, because an edited receipt matches its original outside the mask. Using 21,051 mask-guided tiles instead of one tile per receipt made the same 0.93M-parameter network rank in-domain edits well.
- **Transfer is the open problem.** Each model's evidence holds only on its own kind of receipt: dense on CORD/SROIE, TruFor on WildReceipt. Without labelled receipts from the shifted corpus, no combination weight or cutoff can be fitted for it.
- **Latency trades directly against accuracy.** Overlapping tiles matter because small edits straddle tile boundaries. Removing the overlap gets to 144 ms but costs 0.057 test AUROC. Int8 saves only about 12% more.
- **Explanations are weak.** The study model's top tile touched the edit on 14.5% of edited receipts. The dense model's top tile touches it on 68% of edited test receipts, but it is still a cue, not a localization.

The deployed studio and the frozen routing policy use residual-42 throughout. None of the follow-ups replaced it.

## 3. How the study was run

The rules below were fixed before testing and are recorded in the [evaluation protocol](SINGLE_IMAGE_PROTOCOL.md) and the [follow-up plan](NEXT_EXPERIMENTS.md#calibration-and-decisions).

- **Source-grouped splits.** Receipts that share a source image stay in one split. Possible cross-split aliases (130 pairs) are quarantined. The contained manifest fits on 585 pairs in 556 groups and calibrates on 145 pairs in 141 groups. [Containment audit](../results/receipt-protocol-v1-contained/audit.json)
- **Calibration is separate.** Platt scaling, the nominal 5% false-positive cutoff and the 0.55 confidence gate are fitted on the calibration split only, never on the split being scored.
- **Lock before reserved scoring.** Every experiment runs a validation pilot first. Then a lock file records the code, recipe, manifest and checkpoint digests. Only after that are the reserved test and WildReceipt splits scored, once. The scorers refuse reserved splits without a matching lock.
- **Retrospective, not fresh.** Test and WildReceipt were inspected in earlier phases, so all results on them are retrospective comparisons. A fresh, source-disjoint cohort is still pending. [Fresh shift evaluation](FRESH_SHIFT_EVALUATION.md)
- **Uncertainty.** Method comparisons use paired source-group bootstrap intervals (1,000 draws). Seed variation is reported separately as mean ± SD over three seeds.
- **Determinism.** `research/seeding.py` seeds Python, NumPy and PyTorch and turns on deterministic algorithms. Each `fit.json` records the seed.

## 4. Repository map

```
Forgery_Lens/
├── api/                    FastAPI service for the historical synthetic model (no web pages)
├── research/
│   ├── receipt/            the single-image receipt study (below)
│   ├── manifest.py         manifest loading and file digests
│   └── seeding.py          seed_everything()
├── web/
│   ├── frontend/           Next.js Receipt Studio (static export, deployed to Cloudflare)
│   ├── specimens/          fictional receipt specimens used by the studio and tests
│   └── reference/          local-only two-image reference comparison studio
├── results/                aggregate evidence JSON (index: results/README.md)
├── release/                historical synthetic model (model.npz) and its metrics
├── docs/                   this guide, report, model card, protocols, experiment records
├── notebooks/              Colab notebook used for the large-image TruFor scoring
├── scripts/                setup.py, reproduce.py/.sh/.ps1
├── tests/                  pytest suite, browser smoke test, container QA
├── Dockerfile, render.yaml API container
└── Makefile                setup, test, test-api, lint, demo, reproduce
```

Ignored local-only folders: `data/` (AIForge assets), `artifacts/` (manifests, frozen study runs, caches) and `runs/` (Phase 5 and 6 run outputs). They hold licensed images and derived weights and are never committed.

Key modules in `research/receipt/`:

| Module | What it does |
| --- | --- |
| `protocol.py`, `folds.py` | Containment audit, split groups and five-fold assignments |
| `study.py`, `model.py` | Training matrix for the original study (whole, frozen, partial, full, residual) |
| `retrospective.py`, `forms.py` | Frozen-policy scoring of the historical test, WildReceipt and XFUND |
| `ablations.py`, `pareto.py`, `distill.py`, `stress.py`, `explain.py` | Ablations, size/latency and distillation, stress and attribution studies |
| `next_baselines.py`, `baseline_features.py` | Five-fold DCT and ELA baselines |
| `trufor_panel.py`, `trufor_full.py` | TruFor panel pilot and full-cohort scoring with resumable score files |
| `dense.py` | Dense mask-supervised detector: train, score, lock |
| `dense_report.py` | Seed-mean summaries, targets and paired comparisons for dense runs |
| `ensemble.py` | Dense + TruFor ensemble (validation and held-out stages) |
| `dense_stride.py` | Rescoring at a 112 px stride with its own lock |
| `dense_int8.py` | Int8 / frozen-graph latency pilot |
| `demo.py` | Local Streamlit demo of the frozen detector |
| `metrics.py` | AUROC, calibration, operating points and bootstrap intervals |

## 5. Setting up

**Python.** Python 3.10 or newer; the pins are in `constraints.txt` (PyTorch 2.12.0, torchvision 0.27.0, CPU builds). From the repository root:

```sh
python -m venv .venv
# activate it (.venv\Scripts\activate on Windows, source .venv/bin/activate elsewhere)
python scripts/setup.py
```

`scripts/setup.py` installs from the PyTorch CPU index and falls back to PyPI if that index is unreachable. For the exact measured research environment, use `research/requirements-receipt.txt` as described in the [reproduction guide](SINGLE_IMAGE_REPRODUCTION.md#local-cpu-environment). For the API alone, `api/requirements.txt` is enough and needs no PyTorch.

**Node.** Node.js 20.9 or newer, for the studio only.

**Private inputs.** The licensed dataset, the manifests and every trained checkpoint stay local. To run the research code you need:

- the official AIForge-Doc v2.0.1 paired archive, extracted to `data/aiforge/assets`;
- the TorchVision ImageNet MobileNetV3-Small checkpoint, `mobilenet_v3_small-047dcff4.pth`, with the SHA-256 given in the [checkpoint provenance](SINGLE_IMAGE_REPRODUCTION.md#pretrained-checkpoint-provenance);
- the contained manifest, `artifacts/receipt-protocol-v1-contained/manifest.csv`, rebuilt by the protocol stage.

Run `python scripts/reproduce.py` to print the sources and access instructions. Without these files, the tests that need them skip themselves, and everything else still works.

## 6. Running the studio, API and demo

| What | Command | Notes |
| --- | --- | --- |
| Receipt Studio (web) | `npm --prefix web/frontend run setup`, then `npm --prefix web/frontend run demo` | Open `localhost:3000`. Replays saved results for fictional specimens; your own images are previewed in the browser only. Live: [Cloudflare Worker](https://patient-cake-9531.marboo786.workers.dev/). |
| API (historical model) | `python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-access-log` | Or `docker build -t forgerylens .` then `docker run --rm -p 8000:8000 forgerylens`. Scores only allowlisted fictional specimens. [API contract](API_CONTRACT.md) |
| Frozen receipt detector (Streamlit) | See the [demo guide](DEMO_GUIDE.md#frozen-receipt-detector) | Needs the private residual-42 run. Binds to loopback and stores no uploads. |
| Reference comparison studio | `FORGERYLENS_REFERENCE_RESEARCH=1` with the API, then `/studio` | Loopback only. [Demo guide](DEMO_GUIDE.md#reference-comparison-studio-local-research-mode) |

Deploying the studio is covered in [deployment](DEPLOYMENT.md). Open deployment checks are in [project status](PROJECT_STATUS.md#receipt-studio-release-checks).

## 7. Tests, lint and CI

| Task | Command |
| --- | --- |
| Full test suite | `make test` or `python -m pytest` |
| API tests only (no torch) | `make test-api` |
| Show why tests skipped | `python -m pytest -q -rs` |
| Python lint | `make lint` (ruff on `api research scripts tests web/frontend/scripts`) |
| Studio lint and unit tests | `npm --prefix web/frontend run lint`, `npm --prefix web/frontend test` |

GitHub Actions runs six checks on every push and pull request to `main`: lint, CPU pytest with a coverage floor, API tests on Python 3.10 and 3.13, a studio build with Chromium checks, and Docker container checks. The API-only jobs install no torch or scikit-learn. A research test module must therefore start with `pytest.importorskip("torch")` (or `"sklearn"`) to be skipped there rather than fail at collection. With the private files present, the local suite currently runs 137 tests.

## 8. Reproducing the experiments

The [reproduction guide](SINGLE_IMAGE_REPRODUCTION.md) has every command. The order is:

1. **Protocol and data.** Containment audit and manifest (`scripts/reproduce.sh` or `.ps1` with `--plan` first).
2. **Original study.** Training matrix, three seeds, frozen policy, retrospective test, WildReceipt and XFUND.
3. **Follow-up studies.** Ablations, stress, attribution, size and latency, and the course-paper follow-up.
4. **Phase 5.** Five-fold DCT/ELA baselines and full-cohort TruFor (CPU, plus a hosted GPU for the 110 largest images; see the [Colab notebook](../notebooks/README.md)).
5. **Phase 6.** Dense detector, ensemble, stride 112 and the int8 pilot. [Commands](SINGLE_IMAGE_REPRODUCTION.md#reproduce-the-phase-6-dense-follow-ups)

Runtimes on the 8-thread development CPU:

| Run | Time |
| --- | --- |
| Original selected fit | 26.6 s |
| Full dense run (three seeds, all splits) | about 2.5 h |
| Stride rescoring | 23 min |
| Int8 pilot | a few minutes |
| Full-cohort TruFor | many hours on CPU |

Every run writes to a new folder and refuses to overwrite.

Each run also has a check that its numbers come back. `tests/test_published_results.py` compares the studio's published numbers with `results/`. With the private files present, it reruns the exporters, which must match byte for byte. `artifacts/MANIFEST.sha256` and [`results/private-artifacts.sha256`](../results/private-artifacts.sha256) hold the digests of every private input the published numbers depend on.

## 9. Where the evidence lives

| You want | Go to |
| --- | --- |
| The formal write-up | [Course report (PDF)](ForgeryLens_Technical_Report.pdf), [LaTeX source](ForgeryLens_Technical_Report.tex) |
| The frozen model, its policy and limits | [Model card](MODEL_CARD.md) |
| Every receipt experiment, one line each | [Experiment ledger](SINGLE_IMAGE_RESULTS.md) |
| Phase 5 and 6 methods and tables | [Follow-up record](NEXT_EXPERIMENTS.md), ending in its [closing summary](NEXT_EXPERIMENTS.md#where-phase-5-and-6-leave-the-project) |
| Ablations, stress, attribution, size and latency | [Ablations](RECEIPT_ABLATIONS.md), [stress](RECEIPT_STRESS.md), [explainability](RECEIPT_EXPLAINABILITY.md), [Pareto](RECEIPT_PARETO.md) |
| Independent recomputation of the headline metrics | [Independent audit](SINGLE_IMAGE_INDEPENDENT_AUDIT.md) |
| Raw aggregate numbers | [`results/`](../results/README.md): each run's lock, summary and metrics JSON |
| Why decisions were made | [Research decisions](RESEARCH_DECISIONS.md), [audit and fix plan](AUDIT_AND_FIX_PLAN.md) |
| What is deployed and what is left | [Project status](PROJECT_STATUS.md) |
| Earlier phases A–H | [Research history](history/README.md) |
| Presenting the project | [Presentation outline](PRESENTATION_OUTLINE.md) |

## 10. Adding a new experiment

Phase 5 and 6 followed one checklist. Keep to it so new results stay comparable:

1. **Write the question and the recipe first,** in a new section of [NEXT_EXPERIMENTS.md](NEXT_EXPERIMENTS.md). Fix the recipe before any split is evaluated.
2. **Put the code in its own module** under `research/receipt/`. Do not edit a module whose digest is recorded in an existing lock. Import it instead, as `dense_stride.py` does with `dense.py`.
3. **Pilot on seed-42 validation** only. Estimate the cost of the full run, and ask before anything expected to exceed about 10 minutes.
4. **Write a lock** that records the code SHA-256, the manifest and checkpoint digests, and the settings. Then score `test` and `shifted_test` once. The scorer should refuse reserved splits without a matching lock.
5. **Copy only aggregate JSON** (lock, summary, metrics) into `results/<run>/`. Images, manifests, per-document CSVs and checkpoints stay in `runs/` or `artifacts/`. Weights are not published.
6. **Report it honestly,** with paired bootstrap intervals against the right comparator, seed means ± SD, the effect on the eight targets, and what the result does not show. Record negative results too: the ensemble and int8 pilots are recorded alongside the positive results.
7. **Add a small test** that starts with `pytest.importorskip`. Run `python -m pytest` and `make lint`, then open a pull request and let CI pass before merging.
8. **Update the indexes:** the [ledger](SINGLE_IMAGE_RESULTS.md#phase-6-follow-ups), [results index](../results/README.md), [project status](PROJECT_STATUS.md) and, if a target moves, the [model card](MODEL_CARD.md) and README.

## 11. Limitations and open work

**Limitations.**

- **Ranking.** The frozen model ranks at chance. The dense model ranks in-domain edits well but transfers weakly to WildReceipt.
- **Shared generator.** Both shift cohorts share the AIForge edit generator. Real fraud and other editing tools are untested.
- **Open-set rejection** is unvalidated, because the confidence gate also defers clean receipts.
- **Retrospective splits.** All test results are retrospective, since those splits were inspected in earlier phases.
- **Untested dense model.** The dense model has not been stress-tested for blur, compression or lighting.

**Open work, roughly in order of value:**

1. **Fresh confirmation.** Collect a rights-cleared, source-disjoint cohort and score the locked models on it once. [Intake protocol](FRESH_SHIFT_EVALUATION.md)
2. **Shift-aware calibration.** A small labelled WildReceipt calibration slice, or a corpus-aware router. This is the prerequisite for any ensemble or usable shifted cutoff. It would end WildReceipt's use as an untouched test.
3. **A lighter dense backbone.** A smaller or distilled backbone, for the 100 ms target without the stride penalty. This needs new training.
4. **XFUND for TruFor,** and a stress run of the dense model.
5. **The untried planned families:** whole-receipt MIL, the U-Net segmenters and a controlled generator shift ([plan](NEXT_EXPERIMENTS.md#experiments-and-order)).
6. **Deployment checks:** the hosted Cloudflare smoke test and a physical-phone check ([release checks](PROJECT_STATUS.md#receipt-studio-release-checks)).

## 12. Licensing, privacy and authorship

- **Code** is [MIT licensed](../LICENSE).
- **AIForge-Doc v2** is CC BY-NC-SA 4.0. Weights trained on it are treated as inheriting those noncommercial share-alike terms. For that reason no checkpoint is published, and the weights stay local ([audit item 5.3](AUDIT_AND_FIX_PLAN.md#phase-5-reproducibility-and-private-artifacts-ws)).
- **Privacy.** The demos process uploads in memory and keep nothing. The public studio never uploads a user's image.
- **Authorship.** Authors and their contributions, and how OpenAI Codex and Anthropic's Claude Code assisted, are recorded in the [authorship and AI disclosure](AUTHORSHIP_AND_AI_DISCLOSURE.md).

## 13. Glossary

| Term | Meaning here |
| --- | --- |
| AUROC | Probability that a random edited receipt scores above a random genuine one. 0.5 is chance, 1.0 is perfect. |
| Tile | A 112 × 112 px crop at native resolution. A receipt's score is the mean of its three highest tile logits. |
| Stride | Step between tile origins. At 56 px, neighbouring tiles overlap by half; at 112 px they do not overlap. |
| Calibration | Platt scaling fitted on the calibration split, mapping a logit to a probability. |
| Nominal 5% cutoff | The logit above which 5% of genuine calibration receipts fall. It sets the priority-review flag. |
| Confidence gate | A receipt is answered only if `max(p, 1 − p) ≥ 0.55`, and deferred to manual review otherwise. |
| Coverage / accepted error | The share of receipts the gate answers, and the error rate among those answered. |
| ECE | Expected calibration error: the gap between predicted probabilities and observed frequencies. |
| Source group | Receipts derived from the same source image. Splits and bootstrap resampling work on groups, not single images. |
| Lock | A JSON file of code, manifest and checkpoint digests, written before reserved splits are scored. |
| Retrospective | Scored on a split that had been looked at in an earlier phase, as opposed to a fresh, untouched one. |
| Residual-42 | The frozen study checkpoint: residual-enhanced MobileNetV3-Small, seed 42. |
| Dense detector | The same network retrained on mask-guided tiles with a high-pass input (`receipt-dense-v1`). |
