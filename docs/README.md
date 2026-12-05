# ForgeryLens documentation

Start with the [project guide](GUIDE.md), which explains the project end to end and links everything else. The [course report](ForgeryLens_Technical_Report.pdf) and the [model card](MODEL_CARD.md) are the formal records. Everything is grouped below.

## The study and its results

| Document | What it covers |
| --- | --- |
| [Project guide](GUIDE.md) | What the project is, how to run and reproduce it, every finding and where its evidence lives |
| [Course report](ForgeryLens_Technical_Report.pdf) ([LaTeX source](ForgeryLens_Technical_Report.tex)) | Study design, measured results and conclusions |
| [Model card](MODEL_CARD.md) | Frozen detector, operating policy, evidence and limits |
| [Experiment ledger](SINGLE_IMAGE_RESULTS.md) | Every receipt experiment and where its result files are |
| [Ablations](RECEIPT_ABLATIONS.md) | Controlled three-seed recipe changes |
| [Stress test](RECEIPT_STRESS.md) | Blur, JPEG, lighting and occlusion against the frozen detector |
| [Explainability](RECEIPT_EXPLAINABILITY.md) | Attribution checks and documented failure cases |
| [Size and latency](RECEIPT_PARETO.md) | Compression and distillation trade-offs on CPU |
| [Follow-up baselines](NEXT_EXPERIMENTS.md) | Five-fold DCT, ELA and residual comparison, full-cohort TruFor, the dense detector, the TruFor ensemble, the stride and int8 latency studies, and the closing summary |
| [Independent audit](SINGLE_IMAGE_INDEPENDENT_AUDIT.md) | Recomputed metrics and the TruFor panel and full-cohort baseline |

## Protocol, data and reproduction

| Document | What it covers |
| --- | --- |
| [Evaluation protocol](SINGLE_IMAGE_PROTOCOL.md) | Splits, freezing rules and metrics, fixed before testing |
| [Requirements](REQUIREMENTS.md) | The reimbursement-review use case the study models and its targets |
| [Dataset audit](DATASET_AUDIT.md) | Candidate datasets and the AIForge-Doc receipt audit |
| [Reproduction guide](SINGLE_IMAGE_REPRODUCTION.md) | Data access, pinned environment and every command for a rerun |
| [Fresh shift evaluation](FRESH_SHIFT_EVALUATION.md) | The pending source-disjoint evaluation and its intake protocol |
| [Physical capture guide](REAL_CAPTURE_COLLECTION_GUIDE.md) | How to collect an independent camera-capture test set |
| [Research decisions](RESEARCH_DECISIONS.md) | Template log for team decisions and their evidence |

## Running and shipping

| Document | What it covers |
| --- | --- |
| [Project status](PROJECT_STATUS.md) | What is deployed, CI coverage, release checks and history |
| [Demo guide](DEMO_GUIDE.md) | The public studio, the local Streamlit detector and the reference studio |
| [Deployment](DEPLOYMENT.md) | Cloudflare studio, the historical-model API and its settings |
| [API contract](API_CONTRACT.md) | Endpoints, limits, headers, logging and the saved-result format |
| [Audit and fix plan](AUDIT_AND_FIX_PLAN.md) | Known gaps and the plan to close them, with progress |

## Course records

| Document | What it covers |
| --- | --- |
| [Authorship and AI disclosure](AUTHORSHIP_AND_AI_DISCLOSURE.md) | Who did what, and how AI assistance was used |
| [Presentation outline](PRESENTATION_OUTLINE.md) | Rehearsal scaffold for the course presentation |

Earlier phases A–H, including the historical whole-image benchmark and the synthetic-model release, are in [research history](history/README.md).
