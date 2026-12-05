<div align="center">

# 🔍 ForgeryLens  

**Can a small CNN spot an edited receipt from a single image? A measured study, with an interactive studio to inspect the answer.**

[![CI](https://github.com/marbo786/Forgery_Lens/actions/workflows/release-qa.yml/badge.svg)](https://github.com/marbo786/Forgery_Lens/actions/workflows/release-qa.yml)
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-MobileNetV3--Small-EE4C2C?logo=pytorch&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Cloudflare](https://img.shields.io/badge/Cloudflare-Workers-F38020?logo=cloudflare&logoColor=white)
[![License](https://img.shields.io/badge/Code-MIT-green)](LICENSE)

[Live studio](https://patient-cake-9531.marboo786.workers.dev/) · [Project guide](docs/GUIDE.md) · [Course report](docs/ForgeryLens_Technical_Report.pdf) · [Model card](docs/MODEL_CARD.md) · [Docs](docs/README.md)

<img src="docs/figures/studio-hero.png" alt="ForgeryLens studio showing a fictional receipt where the model's top tile misses the edit" width="100%">

</div>

> [!WARNING]
> **Research prototype.** The frozen study model performs near chance. A follow-up detector reaches about 0.80 AUROC on CORD/SROIE but still misses most review targets. Do not use either for real reimbursement or fraud decisions.

---

## 📌 Overview

ForgeryLens is an AI341 (Deep Neural Networks) study at GIKI on detecting localized edits in receipt images using [AIForge-Doc v2](https://huggingface.co/datasets/Scam-AI/AIForge-Doc-v2). A residual-enhanced MobileNetV3-Small scores native-resolution tiles, pools the strongest ones into a document score, and highlights its top tile.

The frozen study result is negative: AUROC stays around **0.50 to 0.53** across the reported detector evaluations below. A follow-up that trains on many mask-guided tiles instead of one per receipt lifts CORD/SROIE AUROC to about **0.80**, with a smaller gain on WildReceipt. The project's value is in how both were measured.

- **Leakage control:** source-grouped splits, with possible cross-split aliases quarantined
- **Frozen policy:** calibration and cutoffs locked for the holdout probes
- **Broad testing:** corpus shift, held-back forms, perturbation stress, ablations over three seeds
- **Honest attribution:** deletion controls and documented failure cases
- **Traceability:** saved result JSON for the reported runs

## 📊 Results

Frozen checkpoint: `residual-42`, 927,585 parameters.

| Cohort | Images | AUROC | Recall / FPR at frozen cutoff | Evidence |
| --- | ---: | ---: | ---: | --- |
| CORD/SROIE development | 400 | 0.5126 | 12.0% / 10.5% | [metrics](results/receipt-study-v1/residual-42/metrics.json) |
| CORD/SROIE retrospective test | 442 | 0.5134 | 13.1% / 9.5% | [test](results/receipt-retrospective-v1/test.json) |
| WildReceipt corpus shift | 2,672 | 0.5015 | 2.9% / 2.4% | [shifted test](results/receipt-retrospective-v1/shifted_test.json) |
| XFUND held-back forms | 836 | 0.5007 | 87.8% / 87.6% | [metrics](results/receipt-xfund-v1/metrics.json) |

The cutoff targets a nominal 5% false-positive rate on receipt calibration data. On XFUND it flags almost everything, genuine or edited. Recall and FPR are measured before confidence gating.

### External baseline: pretrained TruFor

The pinned, pretrained [TruFor](https://github.com/grip-unina/TruFor) forensic model was scored on every receipt in the same splits, with its cutoff fit on calibration only.

| Cohort | Images | TruFor AUROC [95% CI] | Residual-42 AUROC | Paired difference [95% CI] |
| --- | ---: | ---: | ---: | ---: |
| CORD/SROIE development | 400 | 0.512 [0.498, 0.525] | 0.513 | −0.001 [−0.017, 0.014] |
| CORD/SROIE retrospective test | 442 | 0.505 [0.496, 0.513] | 0.513 | −0.009 [−0.021, 0.001] |
| WildReceipt corpus shift | 2,672 | **0.819** [0.805, 0.832] | 0.502 | **+0.318** [0.304, 0.331] |

TruFor is also at chance in-domain, but it ranks WildReceipt edits well. Its calibrated cutoff does not carry over: it flags only 0.4% of WildReceipt edits. Why the shifted corpus is easier has not been established. XFUND was not scored. See the [full result](docs/NEXT_EXPERIMENTS.md#full-cohort-trufor-result) and [metrics](results/trufor-full-v1/).

### Follow-up: dense mask-supervised detector

Edited receipts match their originals outside the edit mask, so the masks give exact tile labels. The same 927,585-parameter network was retrained on 21,051 mask-guided tiles, each edit tile paired with the same tile from the original, using a high-pass input. Three seeds were trained, and the recipe was locked before test and WildReceipt were scored.

| Cohort | Images | AUROC, mean ± SD (3 seeds) | Seed 42 paired difference vs residual-42 [95% CI] |
| --- | ---: | ---: | ---: |
| CORD/SROIE development | 400 | 0.793 ± 0.011 | +0.268 [0.236, 0.302] |
| CORD/SROIE retrospective test | 442 | **0.806** ± 0.007 | **+0.285** [0.251, 0.317] |
| WildReceipt corpus shift | 2,672 | 0.565 ± 0.003 | +0.060 [0.052, 0.067] |

It meets 3 of the 8 targets, up from 2. Development coverage (86.6%) and queue load (53 reviews per 1,000) now pass. WildReceipt calibration (ECE 0.155) no longer does, and recall, accepted error and latency (551 ms) still miss. See the [full result](docs/NEXT_EXPERIMENTS.md#dense-mask-supervised-detector) and [summary](results/receipt-dense-v1/summary.json).

### Follow-ups on the dense detector

| Experiment | Result | Verdict |
| --- | --- | --- |
| [Ensemble with TruFor](docs/NEXT_EXPERIMENTS.md#trufor-ensemble): equal-weight mean of standardized logits | Test AUROC 0.680 (dense 0.781), WildReceipt 0.739 (TruFor 0.819) on the shared subset | Negative: worse than the better single model on each corpus |
| [112 px stride](docs/NEXT_EXPERIMENTS.md#dense-detector-at-a-112-px-stride): no tile overlap, same checkpoints | Median latency 551 → 144 ms; test AUROC 0.806 → 0.749, all three paired intervals below zero | 3.8× faster but less accurate; still 3 of 8 targets; 56 px stays the reported setting |
| [Int8 inference](docs/NEXT_EXPERIMENTS.md#int8-dense-detector-at-a-112-px-stride-negative-pilot) at 112 px (seed-42 validation pilot) | 12% faster at the median (162 → 142 ms), −0.016 AUROC | Negative: not adopted, reserved splits not scored |

No configuration reaches the 100 ms CPU target without giving up most of the accuracy gain. The [closing summary](docs/NEXT_EXPERIMENTS.md#where-phase-5-and-6-leave-the-project) lists what is settled and what is still open.

### Training recipes (development, seeds 42 / 17 / 71)

| Recipe | Mean AUROC ± seed SD | Mean AP |
| --- | ---: | ---: |
| Whole-image RGB | 0.4999 ± 0.0008 | 0.5058 |
| Native RGB, frozen encoder | 0.5046 ± 0.0018 | 0.5030 |
| Native RGB, partial fine-tuning | 0.5123 ± 0.0014 | 0.5140 |
| Native RGB, full fine-tuning | 0.5197 ± 0.0081 | 0.5206 |
| **Native RGB + residual, full fine-tuning** | **0.5218 ± 0.0096** | 0.5194 |

Residual enhancement was selected by the predeclared AUROC ranking, but paired intervals against full RGB include zero. See the [experiment ledger](docs/SINGLE_IMAGE_RESULTS.md).

## 🏗️ Architecture

```
                      Receipt image (JPEG / PNG / WebP)
                                     │
                                     ▼
                   ┌───────────────────────────────────┐
                   │ Decode · EXIF orientation · limits│
                   └─────────────────┬─────────────────┘
                                     ▼
                   ┌───────────────────────────────────┐
                   │ 112 px native-resolution tiles    │
                   └─────────────────┬─────────────────┘
                                     ▼
                   ┌───────────────────────────────────┐
                   │ Residual boost → MobileNetV3-Small│
                   └─────────────────┬─────────────────┘
                          per-tile logits
                      ┌──────────────┴──────────────┐
                      ▼                             ▼
             mean of top 3 logits            highest-scoring tile
                      │                       (location cue only)
                      ▼
              Platt calibration
                      │
                      ▼
          Routing policy receipt-preview-v1
                      │
      ┌───────────────┼──────────────────┐
      ▼               ▼                  ▼
 Prioritize      Normal queue       Inconclusive
   review                         (manual review)
```

Confidence is `max(p, 1 − p)` and must reach 0.55. At that gate, coverage is **0%** on both in-domain cohorts and under 0.5% on both shifted cohorts, so almost every receipt goes to manual review.

### Two model paths

| Path | Model | Used by |
| --- | --- | --- |
| Receipt study | Residual MobileNetV3-Small (PyTorch) | Saved studio samples, local Streamlit demo |
| Historical release | Small NumPy model trained on synthetic receipts | `/api/v1/analyze`, Docker image (API only) |

The historical model only scores an allowlist of fictional specimens and returns `inconclusive` for other uploads. MobileNetV3 weights are not included in this repository.

## 🧪 What else was tested

| Study | Finding | Details |
| --- | --- | --- |
| Perturbation stress | Strong blur raised flags on genuine and edited receipts alike (8.33% → 25.00% each) | [Stress](docs/RECEIPT_STRESS.md) |
| Attribution | Deleting the highlight gave a lower logit than off-mask deletion on 48/48 documents; this does not show it finds the edit | [Explainability](docs/RECEIPT_EXPLAINABILITY.md) |
| Edit localization | Top tile intersected the edit on 14.5% of edited development receipts, mean IoU 0.0165 | [Ledger](docs/SINGLE_IMAGE_RESULTS.md) |
| Ablations | Controlled three-seed recipe changes | [Ablations](docs/RECEIPT_ABLATIONS.md) |
| Size and latency | Compression and distillation trade-offs on CPU | [Pareto](docs/RECEIPT_PARETO.md) |
| Cross-generator | AUROC near 0.5 on matched v1 and v2 edits | [Ledger](docs/SINGLE_IMAGE_RESULTS.md#matched-aiforge-v1-and-v2-receipts) |
| Hand-crafted baselines | Five-fold DCT 0.517 and ELA 0.515 AUROC against 0.519 for the residual model; both paired intervals span zero | [Follow-up baselines](docs/NEXT_EXPERIMENTS.md#matched-development-baselines) |

A fresh, source-disjoint shift evaluation is [still pending](docs/FRESH_SHIFT_EVALUATION.md).

## 🚀 Try the demo

Requires Node.js 20.9 or newer. From the repository root:

```sh
npm --prefix web/frontend run setup
npm --prefix web/frontend run demo
```

Open [localhost:3000](http://localhost:3000). The studio replays saved outputs for fictional receipts, with zoom, tile grid and overlay opacity controls. Your own images are previewed in the browser only; they are never uploaded or analyzed.

### Run the API (historical model)

```sh
python -m pip install -r api/requirements.txt
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Or with Docker:

```sh
docker build -t forgerylens .
docker run --rm -p 8000:8000 forgerylens
```

The API serves no web pages. To score your own receipts with the MobileNetV3 detector, use the local Streamlit demo, which needs private artifacts. See the [demo guide](docs/DEMO_GUIDE.md#frozen-receipt-detector).

## 🔌 API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Service status and model readiness |
| `GET` | `/api/v1/ready` | Returns 503 if the model is unavailable |
| `GET` | `/api/v1/model-info` | Version, scope and input limits |
| `POST` | `/api/v1/analyze` | Historical model, raw image bytes |
| `GET` | `/api/v1/experiments/{section}` | `summary`, `calibration`, `robustness` or `ablations` |

Uploads are capped at 8 MiB and 16 megapixels, single frame. `/api/v1/analyze` also has per-client rate limiting and a bounded queue. Full details are in the [API contract](docs/API_CONTRACT.md).

## 🛠️ Development

| Task | With Make | Without Make |
| --- | --- | --- |
| Install dependencies | `make setup` | `python scripts/setup.py` |
| Run tests | `make test` | `python -m pytest` |
| API tests only (no torch needed) | `make test-api` | `python -m pytest tests/test_api.py tests/test_imaging.py tests/test_signal.py tests/test_analysis_admission.py` |
| Lint | `make lint` | `python -m ruff check api research scripts tests web/frontend/scripts` |
| Studio lint and unit tests | | `npm --prefix web/frontend run lint`, `npm --prefix web/frontend test` |
| Start studio | `make demo` (installs on first run) | `npm --prefix web/frontend run setup`, then `npm --prefix web/frontend run demo` |
| Reproduction inputs | `make reproduce` | `python scripts/reproduce.py` |

Tests that need private datasets or checkpoints are skipped when those are absent. CI runs lint, CPU tests, a studio build with browser checks, and container checks on pushes and pull requests to `main`. To retrain, follow the [reproduction guide](docs/SINGLE_IMAGE_REPRODUCTION.md). To publish the studio, see [deployment](docs/DEPLOYMENT.md).

## 📁 Project structure

```
Forgery_Lens/
├── api/                  # FastAPI service, upload validation, adapters
├── research/             # data prep, training and evaluation
│   └── receipt/          # single-image receipt study
├── web/
│   ├── frontend/         # Next.js studio (static export)
│   ├── specimens/        # fictional receipt specimens shared by studio and tests
│   └── reference/        # local-only reference comparison studio
├── results/              # saved evidence JSON
├── release/              # historical synthetic model and metrics
├── docs/                 # report, model card, protocols, audits
├── tests/                # pytest, smoke and browser checks
├── scripts/              # setup and reproduction
├── Dockerfile
├── render.yaml
└── Makefile
```

## ⚠️ Limitations

- The frozen model ranks near chance. The dense follow-up ranks CORD/SROIE well but transfers weakly to WildReceipt, and neither supports document decisions.
- The highlighted tile can miss the edit or support a false flag.
- Unfamiliar-document rejection is unvalidated.
- The WildReceipt and XFUND cohorts share the same edit generator as the receipt study.
- Synthetic release metrics do not carry over to real receipts.

## 👥 Authors

AI341 Deep Neural Networks · Ghulam Ishaq Khan Institute

| Author | Contribution |
| --- | --- |
| **Mohsin Saeed** | Project coordination, idea, model architecture choice |
| **Hamza Sami** | Experiments and result recording |
| **M. Taha** | Documentation and quality assurance |

OpenAI Codex assisted with implementation, experiments, the demo and technical writing. Anthropic's Claude Code assisted with the Phase 5 verification, the full-cohort TruFor run and later documentation and studio updates. See the [authorship and AI disclosure](docs/AUTHORSHIP_AND_AI_DISCLOSURE.md).

## 📄 License

Project code is [MIT licensed](LICENSE). [AIForge-Doc v2](https://huggingface.co/datasets/Scam-AI/AIForge-Doc-v2#licence) uses [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). ForgeryLens treats AIForge-Doc-derived weights as inheriting those noncommercial share-alike terms and keeps them local. Source datasets and pretrained weights may carry additional terms. See the [checkpoint provenance](docs/SINGLE_IMAGE_REPRODUCTION.md#pretrained-checkpoint-provenance).
