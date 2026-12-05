# Team research decision log

Use one entry per substantive team decision. Record author, date, alternatives, rationale and evidence. Keep the final shifted set sealed during selection.

| Decision to record | Evidence to attach |
| --- | --- |
| Ranked stakeholder targets and cost of errors | Stakeholder rationale and operating constraints |
| Source-group identity and held-out generators | Dataset revisions, manifest, exclusions and leak audit |
| Baseline and proposed architecture | Team-authored model code, configurations and development runs |
| Four single-factor ablations | At least three seeds per configuration and seed-wise results |
| Two efficiency approaches | CPU timing protocol, model size and measured comparison |
| Calibration and rejection | Validation split, fitted parameters, reliability and risk-coverage plots |
| Robustness, OOD and explanations | Stress-test protocol, localized explanations and five failure cases |
| Final operating point | Frozen configuration, held-out results and model card |

AI assistance disclosure template. Identify the boilerplate modules used, describe your own contributions, and record how you verified and understood the generated infrastructure.

## Phase A diagnostic decision

Controlled training on 24 AIForge receipt pairs identified width and update schedule as contributors to the original CNN's weak in-sample fit. The width-24, batch-8 recipe reached 0.82813 training AUROC, but validation AUROC stayed near 0.50 across width and batch controls. Retain the original benchmark as historical, and keep the wider configurations research-only. The next experiment targets local visual evidence with matched receipt patches and fixed validation tiling. The test partitions were excluded from model selection. AI assistance executed and analyzed the runs. [Measured controls and validation](history/MODEL_FAILURE_ANALYSIS.md)

## Phase B diagnostic decision

The crop study found modest held-out discrimination with known edit locations. Fixed tiling and trained pooling showed weak receipt-level transfer. Retain the patch experiments for research and prioritize same-source off-mask negatives before changing backbones. The final test partitions were excluded. [Measured results and AI-assistance attribution](history/PATCH_EVIDENCE_ANALYSIS.md)

## Phase C diagnostic decision

Same-source off-mask negatives improved localization on the 64-pair validation screen. One round of training-only mining gave weaker localization than random sampling at the same seed, and neither approach materially improved receipt AUROC. Follow Outcome B. Preserve PatchNet for one controlled document-supervision comparison before a backbone change. Test partitions and public inference were outside this study. [Measured results and AI-assistance attribution](history/HARD_NEGATIVE_ANALYSIS.md)

## Phase D diagnostic decision

Frozen document-level attention and spatial pooling stayed near chance on the full validation set. The matched MobileNetV3 comparison measured a small pretrained advantage over random initialization and insufficient receipt-level separation. Stop expanding PatchNet MIL. The next comparison should isolate the task and data limitations with a trusted-reference verification baseline and source- and generator-disjoint evaluation for image-only detection. Final test partitions were excluded. [Measured results and AI-assistance attribution](history/MIL_ANALYSIS.md)

## Phase E diagnostic decision

Preserve reference-aligned SSIM as the classical baseline. Exact pairs were easy, simulated acquisition changes lowered recall at low false-positive rates, and the evaluated Siamese model added no benefit. Freeze the existing production path and prioritize an independently captured paired benchmark with legitimate revisions and separately audited source and manipulation provenance. [Measured results and attribution](history/REFERENCE_VERIFICATION_ANALYSIS.md)

## Phase 5 verification decision (5 December 2026)

Treat the frozen residual-42 result as verified, not provisional. Every private artifact matched its recorded digest, both exporters regenerate the published numbers byte for byte, and training is fully seeded. Keep the weights private (CC BY-NC-SA 4.0 inheritance). Pretrained TruFor scored at chance in-domain and 0.819 on WildReceipt, so a stronger off-the-shelf model is not a fix for CORD/SROIE. The next model work should target how little edit signal the study's training used. [Audit and fix plan](AUDIT_AND_FIX_PLAN.md#phase-5-reproducibility-and-private-artifacts-ws) · [Full-cohort TruFor](NEXT_EXPERIMENTS.md#full-cohort-trufor-result)

## Phase 6 model decisions (5–6 December 2026)

Four decisions came out of Phase 6:

- **Dense detector.** Keep it as the reported follow-up, not the deployed model. It lifts CORD/SROIE test AUROC to 0.806 over three seeds but meets only 3 of 8 targets, transfers weakly to WildReceipt, and has not been stress-tested.
- **TruFor ensemble.** Reject it. Without labelled shifted-corpus receipts, neither a weight nor a cutoff can be fitted.
- **Stride.** Keep 56 px as the reported stride. The 112 px stride is the documented latency trade-off.
- **Int8.** Do not adopt it.

Each decision was made on validation evidence before reserved splits were scored. The int8 pilot never scored them. The demo and frozen policy stay on residual-42. AI assistance (Claude Code) implemented and ran these experiments under the team's direction. [Closing summary](NEXT_EXPERIMENTS.md#where-phase-5-and-6-leave-the-project)
