# ForgeryLens model card

> **In short.** A small image model that looks at one receipt photo and estimates whether part of it was edited. On every test set it is no better than a coin flip (AUROC about 0.51), so it almost always answers "inconclusive" and leaves the receipt to a human. Use it only for course research, never to decide a real claim.

## AIForge v2 single-image receipt detector

### What it is for

| | |
| --- | --- |
| **Intended use** | Course research. Can one receipt image help a university finance reviewer decide which reimbursement claims to check first? |
| **Who would use it** | A human reviewer, as one hint among others. A flag means "look at this receipt and check the transaction records", nothing more. |
| **Not for** | Deciding payment, accusing anyone of fraud, scoring documents that aren't receipts, or any use without normal manual review. |

### The model

| | |
| --- | --- |
| **Name** | `receipt-study-v1/residual-42` (seed 42) |
| **Network** | MobileNetV3-Small, starting from TorchVision ImageNet weights, 927,585 parameters |
| **Input** | One receipt image, cut into 112 × 112 pixel squares (tiles) at full resolution |
| **How it scores** | Each tile gets a score. The receipt score is the average of the three highest tile scores. The highest-scoring tile is shown as a hint of where to look. |
| **Extra input step** | A "residual boost" sharpens fine detail before the network sees it |
| **Training data** | AIForge-Doc v2.0.1 receipts from CORD and SROIE: 585 edited/original pairs in 556 source groups, half edited and half genuine |
| **Calibration data** | 145 separate pairs in 141 groups, used only to set the decision rule |
| **Checkpoint** | SHA-256 `2076ae044aaa65e69df5ae941a71ecf64b397c241cd0065ff3fb3533291ff6c5`, kept private (see licence below) |

The pixel masks of the edits were used only during training. At prediction time the model sees only the image.

### How it decides

The score is turned into a probability *p* that the receipt was edited, using Platt scaling fitted on the calibration data. The model is "confident" when *p* or 1 − *p* is at least 0.55. Each receipt then gets one of three outcomes:

| Outcome | When |
| --- | --- |
| **Prioritize review** | Confident, and the score is above the cutoff that flags about 5% of genuine receipts (`logit > 1.4312477111806406`) |
| **Normal queue** | Confident, and *p* < 0.5 |
| **Inconclusive** | Anything else, including bad files and errors. The receipt goes to normal manual review. |

These settings (policy `receipt-preview-v1`) were fixed before the test sets were scored. They are stored in `results/receipt-retrospective-v1/freeze.json`.

### How well it works

**AUROC** is the chance that a random edited receipt scores higher than a random genuine one: 0.5 is a coin flip and 1.0 is perfect.

| Test set | Images | AUROC | Edits caught / genuine wrongly flagged at the cutoff | Answered (not inconclusive) |
| --- | ---: | ---: | ---: | ---: |
| CORD/SROIE development | 400 | 0.513 | 12.0% / 10.5% | 0% |
| CORD/SROIE test (retrospective) | 442 | 0.513 | 13.1% / 9.5% | 0% |
| WildReceipt (different receipt source) | 2,672 | 0.502 | 2.9% / 2.4% | 0.45% |
| XFUND forms (not receipts) | 836 | 0.501 | 87.8% / 87.6% | 0.24% |

How to read this:

- **It can't tell edited from genuine receipts.** On every set it is at coin-flip level. On XFUND it flags nearly everything, edited or not.
- **That's why it almost never answers.** Its probabilities stay close to 50%, so they rarely pass the 0.55 confidence gate. On WildReceipt the full decision rule prioritized zero receipts, sent six genuine and six edited receipts to the normal queue, and left the other 2,660 inconclusive. So 6 of its 12 answers were wrong.
- **Its calibration error looks good, but only because of this.** ECE is 0.008 on development and 0.011 on WildReceipt, because a model that always says "about 50%" is well calibrated on a 50/50 dataset. A constant guess of 50% scored slightly better on both shifted sets.
- **It met 2 of the 8 project targets:** calibration error and model size. The targets are in [requirements](REQUIREMENTS.md).

The "retrospective" test set had been looked at in earlier phases, so it is not a fully fresh test. A fresh, source-disjoint test is [still pending](FRESH_SHIFT_EVALUATION.md).

### Compared with other models

| Model | CORD/SROIE test AUROC | WildReceipt AUROC | Notes |
| --- | ---: | ---: | --- |
| **This model** (residual-42) | 0.513 | 0.502 | The frozen model described in this card |
| Pretrained **TruFor** (published forensic model) | 0.505 | **0.819** | Also a coin flip on our receipts. Strong on WildReceipt, but its cutoff catches only 0.4% of edits there. [Result](NEXT_EXPERIMENTS.md#full-cohort-trufor-result) |
| **Dense detector** (same network, retrained) | **0.806** ± 0.007 | 0.565 | Trained on 21,051 tiles cut around the edits instead of one tile per receipt. Meets 3 of 8 targets, but is 3.5× slower (551 ms). [Result](NEXT_EXPERIMENTS.md#dense-mask-supervised-detector) |
| Dense + TruFor combined | 0.680 | 0.739 | Worse than the better single model on each set. Not adopted. [Result](NEXT_EXPERIMENTS.md#trufor-ensemble) |
| Dense, faster 112 px stride | 0.749 | 0.558 | 144 ms, but less accurate. [Result](NEXT_EXPERIMENTS.md#dense-detector-at-a-112-px-stride) |

Dense values are averages over three training seeds. The ensemble was compared on the subset of receipts both models scored. The dense detector shows the task can be learned in-domain, but it is a research follow-up. The demo and the decision rule above still use residual-42.

### Robustness and explanations

- **Image damage.** On 24 matched pairs, strong blur raised false flags and caught edits alike, from 8.33% to 25.00% each. Strong low light dropped both to zero. [Stress test](RECEIPT_STRESS.md)
- **Unfamiliar inputs.** The demo answered none of 13 odd inputs, but it also answers almost no normal receipts. So this does not show it can reject unfamiliar documents.
- **The highlighted tile.** It touched the actual edit on only 14.5% of edited development receipts. Deleting it lowered the score more than deleting another area in 48 of 48 tests, so it influences the score, but it often isn't the edit. [Explainability](RECEIPT_EXPLAINABILITY.md)
- **Where the evidence gets lost.** Scoring only the tiles that contain the edit ranked the edited receipt higher in 144 of 200 pairs; normal scoring did so in 43 of 200. The model notices something locally, but averaging over the whole receipt hides it.

### Limitations and risks

- **Performance.** It performs at chance and should not be used to route real claims.
- **Shared edit generator.** Both shifted test sets use the same AI edit generator as the training data. Real fraud and other editing tools are untested.
- **The highlight** can point at the wrong place, or support a false flag.
- **A false flag** can delay an honest claimant's reimbursement or bring unfair suspicion. **A missed edit** can delay catching a wrong payment. Reviewers should check transaction records, write down their reasons, and give claimants a chance to explain.

### Privacy and licence

- **Privacy.** The local demo runs on your own computer only (loopback), keeps uploads in memory, and saves nothing. Use only images you are allowed to process. [Demo guide](DEMO_GUIDE.md#frozen-receipt-detector)
- **Licence.** AIForge-Doc v2 is CC BY-NC-SA 4.0 (non-commercial, share-alike). Weights trained on it are treated as carrying the same terms, so they are not published. [Checkpoint provenance](SINGLE_IMAGE_REPRODUCTION.md#pretrained-checkpoint-provenance)

### Evidence

| What | File |
| --- | --- |
| Training record | `results/receipt-study-v1/residual-42/fit.json` |
| Development results | `results/receipt-study-v1/residual-42/metrics.json` |
| Frozen decision rule | `results/receipt-retrospective-v1/freeze.json` |
| Test and WildReceipt results | `results/receipt-retrospective-v1/test.json`, `results/receipt-retrospective-v1/shifted_test.json` |
| XFUND results | `results/receipt-xfund-v1/metrics.json` |
| Data split audit | `results/receipt-protocol-v1-contained/audit.json` |

The full study is in the [experiment ledger](SINGLE_IMAGE_RESULTS.md) and the [course report](ForgeryLens_Technical_Report.pdf). The [project guide](GUIDE.md) explains everything in one place.

## Historical synthetic model

This was an earlier, much simpler model, kept for the record. It is what the public API (`/api/v1/analyze`) still serves.

| | |
| --- | --- |
| **What** | A small NumPy model (`release/model.npz`) trained on fictional, computer-generated receipts with drawn-in edits |
| **Input** | A grayscale image resized to 112 × 160 pixels; it returns a score and a rough evidence map |
| **Results** | On its own synthetic test set: AUROC 0.794, macro F1 0.733. On a shifted synthetic test set: AUROC 0.512, recall 0%. |
| **Scope** | It only scores a fixed list of known fictional specimens and returns "inconclusive" for anything else. That list is a demo restriction, not real unfamiliar-input detection. |
| **Limits** | Synthetic results say nothing about real scans, photos or receipts. Resizing can erase small edits. The evidence map can miss or exaggerate the edited area. It cannot establish authenticity, intent or whether a transaction happened. |
| **Data handling** | Images are processed in memory and not stored. Hosting providers may log routine request metadata. |

AI assistance helped build and document both models. See the [authorship and AI disclosure](AUTHORSHIP_AND_AI_DISCLOSURE.md).
