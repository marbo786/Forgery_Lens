# ForgeryLens presentation outline

Use this as a rehearsal scaffold. The presenters should write the final explanations and confirm each technical claim against the linked records. Allow about eight minutes including the live comparison.

| Time | Segment | Evidence or action |
| --- | --- | --- |
| 0:00–0:45 | Question and use case | Can one receipt image move a reimbursement claim earlier in a reviewer's queue? State the ranked targets: recall, a 5% false-flag budget, coverage, calibration, 100 ms CPU latency. [Requirements](REQUIREMENTS.md) |
| 0:45–1:45 | Data and leakage control | AIForge-Doc v2 receipt pairs, source-grouped splits, quarantined aliases. WildReceipt and XFUND are held-out shift cohorts. Freezing rules came before any test scoring. [Protocol](SINGLE_IMAGE_PROTOCOL.md) |
| 1:45–3:00 | The frozen study: a negative result | Residual MobileNetV3-Small, 927,585 parameters. AUROC 0.51 on development and test, 0.50 on both shifts; 2 of 8 targets; the 0.55 gate defers every in-domain receipt. Show the risk-coverage figure. [Model card](MODEL_CARD.md) |
| 3:00–3:45 | Is it the model or the task? | Pretrained TruFor is also at chance in-domain (0.505) but reaches 0.819 on WildReceipt. Five-fold DCT and ELA baselines also sit at about 0.52. [Full-cohort TruFor](NEXT_EXPERIMENTS.md#full-cohort-trufor-result) |
| 3:45–5:15 | Dense mask supervision | Same network, trained on 21,051 mask-guided tiles with a high-pass input: 0.806 ± 0.007 test AUROC over three seeds, +0.285 paired against residual-42. Meets coverage and queue load (3 of 8), misses WildReceipt transfer, ECE and latency. [Dense result](NEXT_EXPERIMENTS.md#dense-mask-supervised-detector) |
| 5:15–6:15 | Follow-ups that did not close the gap | Ensemble with TruFor: worse than the better single model on each corpus. 112 px stride: 144 ms but −0.057 AUROC. Int8: 12% faster, −0.016 AUROC. [Closing summary](NEXT_EXPERIMENTS.md#where-phase-5-and-6-leave-the-project) |
| 6:15–7:00 | Studio walkthrough | Replay a saved fictional specimen in the [live studio](https://patient-cake-9531.marboo786.workers.dev/). Show the top tile missing the edit, the inconclusive outcome, and the limits section. [Demo guide](DEMO_GUIDE.md) |
| 7:00–8:00 | Limits and what would change the conclusion | Both shift cohorts share the AIForge generator; no fresh source-disjoint cohort; shifted-corpus calibration needs labelled receipts. The evidence supports manual review, not automated routing. [Fresh shift evaluation](FRESH_SHIFT_EVALUATION.md) |

The earlier phases (synthetic release, patches, MIL and the trusted-reference studio) are optional backup slides. Their evidence is in [research history](history/README.md).

## Rehearsal notes

- Open the live studio before presenting and replay one specimen in each theme. If the reference workbench is used as a backup, run it on loopback with the bundled fictional examples.
- If the demo cannot run, use screenshots captured from a verified rehearsal and explicitly identify them as recorded. Use the figures in `docs/figures/` directly from the repository.
- Check the course instructions for accepted files, length, grading criteria, and AI disclosure format. The available project brief limits AI assistance to scaffolding and boilerplate with disclosure. The submission team should independently verify the evidence, author the final interpretation and presentation, and accurately disclose prior assistance already recorded in the repository. Confirm any additional submission details with the course staff or official course materials.
