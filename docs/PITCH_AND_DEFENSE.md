# How to pitch and defend ForgeryLens

A plain-language guide for presenting the project, explaining the results, and answering hard questions. Every number here comes from the [course report](ForgeryLens_Technical_Report.pdf), the [model card](MODEL_CARD.md) or the [follow-up record](NEXT_EXPERIMENTS.md). If you are asked for detail, point to those.

---

## 1. The pitch in 30 seconds

> Fake or edited receipts cost organizations money, and checking every claim by hand is slow. We asked a simple question: **can a small AI model look at one receipt photo and tell a finance reviewer which claims to check first?**
>
> We built the system end to end and tested it very carefully. Our first model could not tell edited receipts from real ones. Neither could a much bigger, well-known forensic AI model, which showed us the problem is genuinely hard.
>
> We then found the reason: the model was learning from far too little of the edit. After we fixed that, the same small model jumped from coin-flip level to about **81% ranking accuracy**. The project's value is that we measured all of this honestly, explained why it happens, and showed what it would take to make it work.

## 2. The story in 2 minutes

Tell it in this order. Each step answers the question the previous one raises.

1. **The problem.** A university finance office gets reimbursement claims with receipt photos. Some receipts are edited, for example with a changed total. Reviewers can't check everything carefully, so a tool that puts suspicious receipts first would help, as long as it doesn't wrongly accuse honest people.
2. **What we set as success.** Before testing, we wrote down eight targets. For example: catch at least 90% of edits, wrongly flag at most 5% of real receipts, and run in under 100 ms on a normal laptop.
3. **What we built.** A small image model, MobileNetV3-Small with under 1 million parameters. It cuts the receipt into small squares (tiles), scores each square, and combines the top scores into one receipt score. Around it we built a calibrated decision rule, a web studio, an API, and automated tests.
4. **What happened.** The frozen model scored about **0.51 AUROC**, which is coin-flip level, on every test set. It met 2 of the 8 targets.
5. **Was it just our model?** No. We ran **TruFor**, a published, much larger forensic model, on all 3,804 receipts. It was also at coin-flip level on the same receipts. So the task itself is hard.
6. **Why it failed, and the proof.** The edits are tiny, about 0.4% of a receipt. Our training used only one square per receipt, so the model barely saw any edited pixels. We retrained the *same* small model on 21,051 squares taken around the edits (the **dense detector**). It reached **0.806 AUROC** on the test set across three separate training runs, and met 3 of the 8 targets.
7. **What is still unsolved.** On a different receipt collection (WildReceipt) the improved model drops to 0.565, and it is too slow (551 ms). We tried three fixes: combining it with TruFor, scoring fewer squares, and compressing the model. Each traded one problem for another, and we recorded each result honestly.
8. **Conclusion.** The tool is not ready for real use and should only support human review. We showed *why* the problem is hard, *what* fixes it in-domain, and *what* is still needed: labelled data from new receipt sources and fresh test receipts.

## 3. The key idea everyone must be able to explain: AUROC

**AUROC** is our main score. Pick one edited receipt and one real receipt at random. AUROC is how often the model gives the edited one the higher score.

- **0.5** = a coin flip. The model has learned nothing useful.
- **0.8** = it gets the order right 8 times out of 10.
- **1.0** = always right.

We use AUROC instead of plain accuracy because it doesn't depend on picking a threshold. It shows whether the model *ranks* receipts correctly, which is exactly what a review queue needs.

## 4. What techniques we used, in simple words

| Technique | What it is | Why we used it |
| --- | --- | --- |
| **Transfer learning** (MobileNetV3-Small, ImageNet weights) | Start from a small model that already knows general image features, then fine-tune it on receipts | Small enough for a laptop CPU (0.93M parameters, the budget was 25M), and it learns faster than from scratch |
| **Tiling at native resolution** | Cut the receipt into 112 × 112 pixel squares without shrinking the image | Edits are tiny; shrinking the image would erase them |
| **Top-3 pooling** | The receipt score is the average of its three most suspicious squares | One edited area should be enough to raise the score |
| **Residual / high-pass input** | Remove the smooth parts of the image so only fine detail and noise remain | Editing tends to leave traces in fine detail, not in the visible content |
| **Mask-supervised dense training** (the fix) | Use the edit masks to cut many training squares exactly around each edit, each paired with the same square from the original | Gives the model thousands of clear examples instead of 585, which turned 0.51 into 0.81 |
| **Calibration** (Platt scaling) | Turn raw scores into probabilities, fitted on a separate set of receipts | So "70% likely edited" actually means about 70% |
| **Confidence gate** | Answer only when the model is at least 55% sure; otherwise send the receipt to a human | Safer to say "not sure" than to guess |
| **Source-grouped splits and leakage checks** | Keep every copy of the same original receipt in one split, and quarantine possible duplicates | So the model can't "cheat" by seeing the same receipt in training and testing |
| **Locking before testing** | Record the exact code and model fingerprints before scoring the test sets, then score each one once | Proves we didn't tune on the test set |
| **Three seeds and bootstrap intervals** | Train three times with different randomness, and resample receipts to get error bars | Shows a result is real and not luck |
| **Stress tests and explainability checks** | Blur, JPEG, low light, covering parts of the receipt; deleting the highlighted square to see if the score drops | Tests robustness and whether the highlight actually matters |
| **Efficiency tests** | INT8 compression, knowledge distillation, and a coarser tile stride | To try to hit the 100 ms CPU target |
| **External baseline** (TruFor) | Run a published forensic model on the same receipts with the same rules | A fair benchmark: is it our model, or the task? |

## 5. Why we didn't get the results we wanted

Say this calmly and directly. It is a finding, not an excuse.

1. **The edits are tiny and very realistic.** A typical edit covers about **0.4%** of a CORD receipt, and the edits were made by modern AI image generators that match the surrounding texture. Even TruFor, a large published forensic model, scored at coin-flip level on these receipts (0.505).
2. **The original training wasted the signal.** Our first model learned from **one square per edited receipt**, 585 in total. Most of those squares were mostly untouched paper, so the model barely saw edited pixels. When we used the masks to cut 21,051 focused squares, the *same* model reached 0.806. That jump is the proof of the diagnosis.
3. **The evidence got lost when combining squares.** In a diagnostic test, scoring only the squares that contain the edit ranked the edited receipt higher in **72%** of pairs. Normal scoring managed **21.5%**. So the model did see something locally, but averaging over the whole receipt drowned it out.
4. **Squares on a fixed grid can cut an edit in half.** Using overlapping squares (56 px steps) gave higher accuracy than non-overlapping ones (112 px). That's why speeding the model up by removing overlap cost accuracy (0.806 → 0.749).
5. **Different receipt collections look different.** WildReceipt photos come from a different source. A model trained on CORD/SROIE learns *their* look, and that doesn't fully carry over. TruFor shows the opposite pattern: good on WildReceipt (0.819) and coin-flip on CORD/SROIE. Without some labelled WildReceipt receipts, no calibration or combination can fix this. We tested that directly with the ensemble.
6. **Speed and accuracy pull in opposite directions.** Accuracy needs many overlapping squares, and squares cost time. At 551 ms the best model is about 5× too slow. Every speed-up we tried cost accuracy.

## 6. Why the project is still worth it

Use these points when someone says "so it didn't work."

1. **We found the real cause and fixed it in-domain.** Going from 0.51 to **0.806** with the same small network, averaged over three separate training runs, is a real result. Compared receipt by receipt, the seed-42 run gained +0.285 AUROC over the original model, with a 95% interval of 0.251 to 0.317: far from zero.
2. **We showed the task is hard, not that our code is broken.** A large published model also failed on the same receipts. That makes our negative result meaningful.
3. **The method was rigorous.** We used leakage control, targets written before testing, locks before test scoring, three seeds, error bars, and stress, explainability and efficiency studies. Every number is saved and traceable in the repository.
4. **We reported negative results honestly.** The TruFor ensemble and INT8 compression didn't help, and we recorded both. In real research and industry, knowing what *doesn't* work saves time and money.
5. **It behaves responsibly.** When unsure, the system sends the receipt to a human instead of guessing. It never claims fraud, and it stores no uploads.
6. **It's a complete, working system.** There is a live web studio on Cloudflare, an API, a Docker image, 137 automated tests and six CI checks on every change. Published numbers regenerate byte for byte from the saved data.
7. **It tells future work exactly what to do next:** labelled receipts from new sources, a fresh test set, and a lighter dense model.

## 7. The numbers to remember

| What | Number |
| --- | --- |
| Original model, test AUROC | **0.513** (coin flip) |
| TruFor (big published model), test AUROC | **0.505** (also coin flip) |
| Dense detector (our fix), test AUROC | **0.806** (3 runs, ± 0.007) |
| Improvement from the fix (seed 42, receipt by receipt) | **+0.285** AUROC (95% interval 0.251–0.317) |
| Dense detector on WildReceipt | **0.565** (weak transfer) |
| TruFor on WildReceipt | **0.819** |
| Targets met: original → dense | **2 → 3** of 8 |
| Model size | **0.93 million** parameters (budget 25 million) |
| Speed: original / dense / dense at 112 px stride | **156 / 551 / 144 ms** (target 100 ms) |
| Receipts scored by TruFor | **3,804** |
| Training squares: original → dense | **585 → 21,051** |
| Typical edit size | **0.4%** of a CORD receipt |
| Automated tests / CI checks | **137 / 6** |

## 8. Tough questions and how to answer them

**"Your model is basically a coin flip. Isn't this a failed project?"**
The *first* model was, and so was a much bigger published model. We treated that as a finding and diagnosed it. The fix took the same model to 0.806. A failed project is one where you don't know why something happened. We know why.

**"Why not just use a bigger, better model?"**
We tried the closest thing: TruFor, a published state-of-the-art forensic model. It was at coin-flip level on the same receipts (0.505). The bottleneck was training signal, not model size. Our fix kept the small model.

**"Your calibration error was excellent (0.011). How can a bad model be well calibrated?"**
Because it predicted about 50% for almost everything. If you always say "50/50" on a 50/50 dataset, you're perfectly calibrated and completely useless. That's why we never judge a model by calibration alone.

**"Why didn't you deploy the improved dense model?"**
It meets only 3 of 8 targets, transfers weakly to a new receipt source (0.565), is about 5× too slow, and hasn't been stress-tested. Deploying it would claim more than the evidence shows.

**"How do we know you didn't tune on the test set?"**
Before scoring the test sets, we wrote a lock file with the exact code and model fingerprints, and the scoring code refuses to run on test data without a matching lock. We were also open that the test receipts had been looked at in earlier phases, so we call those results *retrospective* rather than fresh.

**"How do you know there is no data leakage?"**
We grouped every receipt by its original source image and kept each group in a single split. We also quarantined 130 pairs that might be near-duplicates across splits. The audit is saved in the repository.

**"Why does it work on one collection and not another?"**
Different receipt collections have different cameras, paper, printing and compression. A model learns the "normal look" of its training receipts. TruFor shows the mirror image: good on WildReceipt and bad on ours. Fixing this needs some labelled receipts from the new source.

**"Why didn't combining your model with TruFor give the best of both?"**
We tried it. The combination landed in between: worse than our model on our receipts, and worse than TruFor on WildReceipt. The combiner can't tell which kind of receipt it's looking at, because our calibration data contains only one kind.

**"Why is 551 ms a problem? That's half a second."**
The IT requirement we set was 100 ms on a laptop CPU, so a busy queue stays fast. We tried removing tile overlap (144 ms, but less accurate) and INT8 compression (only 12% faster and slightly less accurate). Neither reached 100 ms without losing most of the accuracy gain.

**"Does the highlighted square actually show the edit?"**
For the original model, only 14.5% of the time, and we say so clearly. For the dense model it's 68%. We present the highlight as a hint for the reviewer, never as proof.

**"Why AUROC and not accuracy?"**
Accuracy depends on one chosen threshold and can look fine even when the model ranks nothing correctly. AUROC measures ranking, which is what a review queue needs. We also report recall, false-flag rate, F1 and calibration.

**"Is this dataset realistic? Are these real frauds?"**
No. They're AI-generated edits from the AIForge-Doc dataset, with exact masks. That is what made careful measurement possible. Real fraud and other editing tools remain untested, and we list that as a limitation.

**"What would you do with more time?"**
Three things:

- collect fresh receipts from new sources to test on;
- get a small labelled set from the new source, to calibrate for it;
- train a lighter dense model to hit the speed target without losing accuracy.

**"How much of this did AI tools do?"**
AI coding assistants helped with implementation, experiments and writing, and this is fully disclosed in the [authorship document](AUTHORSHIP_AND_AI_DISCLOSURE.md). The team set the question, the targets and the decisions, and checked the results. Be ready to explain any number in this guide yourself.

## 9. How to say things, and what not to say

| Say | Don't say |
| --- | --- |
| "It ranks edited receipts correctly about 8 times out of 10 on our test set." | "It detects 80% of fraud." (Different metric, and these aren't real frauds.) |
| "It helps decide which claims a human should check first." | "It catches fraudsters." |
| "The first model was at chance, and here is why." | "The model didn't really work, but…" |
| "We locked the model before scoring the test sets." | "We got the best results on the test set." |
| "A large published model also failed, so the task is hard." | "TruFor is bad." (It is strong on WildReceipt.) |
| "Not ready for real use; it supports manual review." | "It could be deployed with some tuning." |

## 10. Suggested slide order (8 minutes)

| Time | Slide | Key line |
| --- | --- | --- |
| 0:00 | Problem | "Which receipts should a reviewer check first?" |
| 0:45 | Targets | "We set eight targets before we tested anything." |
| 1:30 | Data and fairness | "Grouped splits, leakage checks, locks before testing." |
| 2:15 | First model and result | "0.51: a coin flip, and a big published model got the same." |
| 3:30 | Diagnosis | "Edits are 0.4% of the receipt; we trained on 585 squares." |
| 4:15 | The fix | "Same model, 21,051 focused squares: 0.806." |
| 5:15 | What's still hard | "New receipt sources (0.565) and speed (551 ms)." |
| 6:15 | Demo | Replay a specimen in the [live studio](https://patient-cake-9531.marboo786.workers.dev/) |
| 7:00 | Why it matters | "Honest measurement, a real diagnosis, a clear next step." |

## 11. Rehearsal notes

- **Demo.** Open the [live studio](https://patient-cake-9531.marboo786.workers.dev/) before presenting, and replay one specimen in each theme. If the demo can't run, use screenshots from a rehearsal and say they are recorded. The charts in `docs/figures/` can go straight onto slides.
- **Know your numbers.** Each presenter should be able to explain every number in section 7 without notes, and say where it comes from.
- **Course rules.** Check the course instructions for accepted files, length, grading criteria and the AI-disclosure format. The project brief limits AI assistance to scaffolding and boilerplate, with disclosure. The team should verify the evidence itself, write the final interpretation and slides, and disclose the AI assistance already recorded in the [authorship document](AUTHORSHIP_AND_AI_DISCLOSURE.md).
- **Earlier phases.** The synthetic model, patches, MIL and the trusted-reference studio are optional backup slides. Their evidence is in [research history](history/README.md).

The whole project is explained in the [project guide](GUIDE.md).
