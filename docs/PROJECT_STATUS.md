# ForgeryLens project status

The [project guide](GUIDE.md) is the starting point. The [course report](ForgeryLens_Technical_Report.pdf) and [receipt model card](MODEL_CARD.md) describe the single-image project.

## Current state

| Area | Status |
| --- | --- |
| Public studio | Static Next.js export on [Cloudflare Workers](https://patient-cake-9531.marboo786.workers.dev/). It replays saved outputs for fictional specimens and previews other images locally. There is no live scoring mode. |
| API | FastAPI service (`Dockerfile`, `render.yaml`) serving only the historical synthetic model's API. It has no web pages. The opt-in reference comparison studio is served to loopback clients only. |
| CI | Lint, CPU pytest, studio typecheck, build and Chromium checks, and Docker container checks on every push and pull request to `main`. |
| Research | Phase 5 of the audit plan is complete (5 December 2026): private artifacts verified by checksum, exports byte-identical, training fully seeded. The full-cohort TruFor baseline is at chance on CORD/SROIE and reaches 0.819 AUROC on WildReceipt; XFUND remains unscored. See [follow-up results](NEXT_EXPERIMENTS.md#full-cohort-trufor-result). A dense mask-supervised detector reaches 0.806 AUROC on the CORD/SROIE test over three seeds and meets 3 of 8 targets. See the [dense result](NEXT_EXPERIMENTS.md#dense-mask-supervised-detector). Three follow-ups (6 December 2026) are recorded:

- A TruFor ensemble did not help.
- A 112 px stride cuts latency to 144 ms at −0.057 test AUROC.
- Int8 inference was not worth it.

See the [closing summary](NEXT_EXPERIMENTS.md#where-phase-5-and-6-leave-the-project). |
| Open work | Hosted and physical-phone checks ([release checks](#receipt-studio-release-checks)), XFUND for TruFor, a fresh source-disjoint cohort and the untried Phase 6 model families. See the [audit and fix plan](AUDIT_AND_FIX_PLAN.md#phase-6-the-model-itself-research). |

## Receipt Studio release checks

| Check | Status |
| --- | --- |
| Static export, keyboard controls, reduced motion and static content without JavaScript | Passed locally. Playwright covered 1440, 768 and 390 px in both themes. CI builds the export and runs `tests/browser_smoke.py` on it. |
| Local Lighthouse | Desktop 99 performance and 100 accessibility. Mobile 83 performance and 100 accessibility, with mobile below the 90 target. Rechecked 1 December 2026 (Lighthouse 12.8, mobile, median of three, export served with compression): **93** with DevTools throttling (89 before the Phase 3 changes) and **91** with simulated throttling (89 before). Blocking time fell from 398 to 272 ms. Recheck on the deployed Worker. |
| Mobile scrolling | Emulated Chromium checks passed. Physical-phone verification is pending. |
| Cloudflare | Production deployment and hosted smoke test have yet to be verified. Run `python tests/browser_smoke.py https://patient-cake-9531.marboo786.workers.dev/` after deploying. |

After deployment, load the [Worker](https://patient-cake-9531.marboo786.workers.dev/) in dark and light mode at desktop and mobile widths. Replay a saved specimen, inspect the tile overlay, and try an unsupported PDF. Open interactive charts and adjust the development threshold. With JavaScript disabled, check that results, method and limits remain readable.

[Archived Phase H container gate](history/PHASE_H_RELEASE.md)

## Historical synthetic release and Reference Studio

| Area | Status |
| --- | --- |
| Studio and research explorer | Implemented with editable document viewport, real predictions on curated fictional demo specimens, heatmaps, and measured comparison tables and charts. Retired in December 2026 in favour of the Cloudflare studio. |
| Research release | Trained a baseline, local detector, four controlled variants, and a distilled student. Ran three seeds for each main variant, measured a reduced-precision storage comparison, calibrated on validation, and evaluated clean and shifted synthetic holdouts and image stress tests. |
| Observed performance | Selected model clean macro F1 0.733, recall 0.500 and ROC-AUC 0.794. Shifted macro F1 0.333, recall 0.000 and ROC-AUC 0.512. These are synthetic results. |
| Serving model | The pickle-free NumPy release matched PyTorch at 80 additional inputs. Median warm batch-one CPU forward pass was 2.81 ms. Demo specimens are selected independently of test sets and illustrate model behavior. Unknown user images return inconclusive. |
| Verification | At release, the test suite covered model package loading, image analysis, artifact availability, result schema, OOD abstention, and manifest deduplication. Current checks run in CI. |
| Public deployment | The Docker deployment on Render's free instance originally served a Forensic Studio page from commit `b913eeca97a5ab2e78c6dc7d34a79647ae5295ef`. That page is retired; the service now provides only the API, and the public studio is on Cloudflare. |
| External benchmark | The AIForge-Doc v2.0.1 receipt experiment is complete. After removing 31 duplicate source groups, 2,617 pairs passed the manifest audit. The validation-selected model reached ROC-AUC 0.500 on CORD and SROIE and 0.504 on WildReceipt. Mean mask IoU was 0.022 and 0.026, respectively. See the [benchmark results](history/ForgeryLens_AIForge_Results.md). |
| Native patch evidence | Tight oracle crops averaged 0.574 AUROC across three seeds. Fixed image-only tiling reached 0.520 AUROC with max pooling in a 64-pair validation screen. See the [Phase B analysis](history/PATCH_EVIDENCE_ANALYSIS.md). |
| Off-mask negatives | Random negatives improved top-tile localization across all three seeds. Mined negatives reached 0.521 top-3-pooled receipt AUROC, close to the 0.520 historical max result. See the [Phase C analysis](history/HARD_NEGATIVE_ANALYSIS.md). |
| Document-level MIL | Frozen PatchNet attention reached 0.510 AUROC at best across three full-validation seeds. ImageNet MobileNetV3 attention reached 0.507 on the full split, compared with 0.500 for the randomized control. The research checkpoint remains unsuitable for deployment. See the [MIL analysis](history/MIL_ANALYSIS.md). |
| Reference-assisted verification | Registered SSIM reached 0.647 AUROC on simulated ordinary acquisition differences and 6.7% recall at 4.9% FPR. The Siamese controls stayed near chance. See the [Phase E analysis](history/REFERENCE_VERIFICATION_ANALYSIS.md). |
| Independent reference verification | Frozen registered SSIM policy, private dataset audit, evaluator, and opt-in two-image research Studio implemented. Independent evaluation is blocked on a rights-cleared collection of physical recaptures, edits, revisions, and wrong-reference controls. See the [Phase F analysis](history/REAL_WORLD_VERIFICATION_ANALYSIS.md). |
| Phase G integration | Two-image workbench is the centerpiece of local research mode. The historical Studio is still accessible as a separate mode. Bounded memory-only comparison uploads, reference-coordinate views, and four fictional examples are verified locally. See the [deployment guide](history/DEPLOYMENT_GUIDE.md) and [final research report](history/FINAL_RESEARCH_REPORT.md). |

See the technical report, model card, and release JSON for complete experiment details.
