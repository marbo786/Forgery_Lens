"""Build the three course-deliverable notebooks from committed aggregate results.

Usage: python scripts/build_notebooks.py notebooks, then execute them (see notebooks/README.md).
"""
# ruff: noqa: E501 -- the notebooks' Markdown prose is kept as unwrapped paragraphs.
import sys
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

OUT = Path(sys.argv[1])

SETUP = '''import json
from pathlib import Path

import matplotlib.pyplot as plt

# Run from the repository root or from notebooks/: find the folder that holds results/.
ROOT = next(p for p in (Path.cwd(), *Path.cwd().parents) if (p / "results").is_dir())


def load(path):
    return json.loads((ROOT / "results" / path).read_text(encoding="utf-8"))


def table(rows, headings):
    """Print a plain-text table; notebooks stay readable on GitHub without extra packages."""
    rows = [[str(cell) for cell in row] for row in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headings)]
    print("  ".join(h.ljust(w) for h, w in zip(headings, widths, strict=True)))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)))'''

INPUTS_NOTE = ("**Inputs.** Every number here is read from aggregate JSON committed under `results/`, so the notebook "
               "runs on any machine without the private AIForge images or checkpoints. To regenerate those files, "
               "follow the [reproduction guide](../docs/SINGLE_IMAGE_REPRODUCTION.md). Each section checks its values "
               "against the published report and stops if they differ.")


def notebook(cells):
    nb = new_notebook(cells=cells)
    nb.metadata = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                   "language_info": {"name": "python"}}
    return nb


def md(text):
    return new_markdown_cell(text.strip())


def code(text):
    return new_code_cell(text.strip())


data_baseline = notebook([
    md(f"""
# ForgeryLens 1: data analysis and baseline

Course deliverable 2 (AI341 brief): data analysis and baseline, in-distribution versus shifted.

{INPUTS_NOTE}
"""),
    code(SETUP),
    md("""
## Splits, leakage control and balance

The study groups each edited receipt with its original and with any near-duplicate source (a "connected group"), then assigns whole groups to one split. Groups that might alias across splits are quarantined rather than guessed. Each split is balanced by design: one genuine and one edited image per pair.
"""),
    code('''audit = load("receipt-protocol-v1-contained/audit.json")
print(f"Source receipts: {audit['source_ids']:,}   connected groups: {audit['connected_groups']:,}   "
      f"quarantined groups: {audit['quarantined_groups']}")
assert (audit["source_ids"], audit["quarantined_groups"]) == (2617, 51)

splits = {}
for key, count in audit["counts"].items():
    split, corpus, label = key.split("/")
    splits.setdefault((split, corpus), {})[label] = count
rows = [(split, corpus, c.get("genuine", 0), c.get("manipulated", 0)) for (split, corpus), c in sorted(splits.items())]
table(rows, ["Split", "Corpus", "Genuine", "Edited"])
assert all(genuine == edited for *_, genuine, edited in rows), "every split should be label-balanced"'''),
    md("""
Training uses CORD and SROIE only. WildReceipt is held out as a **corpus shift** and was never used for training or tuning. XFUND forms are a further held-back probe. Because labels are balanced, AUROC 0.5 is chance and a constant predictor scores Brier 0.25.

## Frozen detector: in-distribution versus shifted

`residual-42` is the selected checkpoint (MobileNetV3-Small with a residual boost, seed 42). The cutoff targets a nominal 5% false-positive rate on calibration receipts and was frozen before the retrospective test and shifted cohorts were scored.
"""),
    code('''cohorts = {
    "CORD/SROIE development": "receipt-study-v1/residual-42/metrics.json",
    "CORD/SROIE retrospective test": "receipt-retrospective-v1/test.json",
    "WildReceipt corpus shift": "receipt-retrospective-v1/shifted_test.json",
    "XFUND held-back forms": "receipt-xfund-v1/metrics.json",
}
rows, aurocs = [], {}
for name, path in cohorts.items():
    m = load(path)
    point = m["operating_points"]["0.05"]
    aurocs[name] = m["auroc"]
    rows.append((name, m["documents"], f"{m['auroc']:.4f}",
                 f"{m['classification_at_probability_half']['macro_f1']:.4f}",
                 f"{m['reliability']['ece']:.4f}", f"{point['recall']:.1%} / {point['fpr']:.1%}"))
table(rows, ["Cohort", "Images", "AUROC", "Macro F1 @0.5", "ECE", "Recall / FPR @ cutoff"])
published = [0.5126, 0.5134, 0.5015, 0.5007]
assert [round(v, 4) for v in aurocs.values()] == published, "differs from the published model card"'''),
    md("""
Every cohort sits at chance. On XFUND the receipt cutoff flags almost everything, genuine or edited, because form images score higher overall: a calibration failure under shift, not detection.

## Baselines on the same development receipts

Mean AUROC over seeds 42, 17 and 71 on all 400 development receipts, from the independent recomputation. The whole-image model is the plain transfer-learning baseline; the other rows add one change at a time.
"""),
    code('''dev = load("receipt-verification-v1/recomputed.json")["development"]
recipes = [("whole", "Whole-image RGB (baseline)"), ("frozen", "Native tiles, frozen encoder"),
           ("partial", "Native tiles, partial fine-tuning"), ("full", "Native tiles, full fine-tuning"),
           ("residual", "Native tiles + residual, full fine-tuning")]
rows = [(label, f"{dev[key]['mean_auroc']:.4f} ± {dev[key]['seed_sd']:.4f}") for key, label in recipes]
table(rows, ["Recipe", "Mean AUROC ± seed SD"])
assert round(dev["residual"]["mean_auroc"], 4) == 0.5218 and round(dev["whole"]["mean_auroc"], 4) == 0.4999'''),
    md("""
## External baseline: pretrained TruFor

To check whether the task or the model is the limit, the pinned pretrained TruFor forensic model scored every receipt in the same splits. Its cutoff was fit on calibration only. Intervals resample whole source groups, so each edited receipt moves with its original.
"""),
    code('''rows = []
for role, name in (("validation", "CORD/SROIE development"), ("test", "CORD/SROIE retrospective test"),
                   ("shifted_test", "WildReceipt corpus shift")):
    m = load(f"trufor-full-v1/trufor-{role}.metrics.json")
    low, high = m["fixed_calibration_95"]["auroc"]
    d_low, d_high = m["fixed_calibration_95"]["paired_auroc_delta"]
    rows.append((name, m["documents"], f"{m['auroc']:.3f} [{low:.3f}, {high:.3f}]",
                 f"{m['paired_auroc_delta']:+.3f} [{d_low:+.3f}, {d_high:+.3f}]",
                 f"{m['operating_point']['recall']:.1%}"))
table(rows, ["Cohort", "Images", "TruFor AUROC [95% CI]", "Δ vs residual-42 [95% CI]", "TruFor recall @ cutoff"])
assert round(load("trufor-full-v1/trufor-shifted_test.metrics.json")["auroc"], 3) == 0.819'''),
    code('''names = ["CORD/SROIE\\ndevelopment", "CORD/SROIE\\ntest", "WildReceipt\\nshift"]
residual = [aurocs[name] for name in
            ("CORD/SROIE development", "CORD/SROIE retrospective test", "WildReceipt corpus shift")]
trufor = [load(f"trufor-full-v1/trufor-{r}.metrics.json")["auroc"] for r in ("validation", "test", "shifted_test")]
x = range(len(names))
fig, ax = plt.subplots(figsize=(6.5, 3.2))
ax.bar([i - 0.2 for i in x], residual, width=0.4, label="residual-42 (ours)", color="#7a7a72")
ax.bar([i + 0.2 for i in x], trufor, width=0.4, label="TruFor (pretrained)", color="#8fbf2f")
ax.axhline(0.5, color="black", linestyle="--", linewidth=1, label="chance")
ax.set_xticks(list(x), names)
ax.set_ylim(0.4, 0.9)
ax.set_ylabel("AUROC")
ax.legend(frameon=False, loc="upper left")
ax.set_title("In-distribution versus shifted ranking")
plt.tight_layout()'''),
    md("""
**Reading.** Both models are at chance in-distribution, so a stronger pretrained forensic model does not rescue the CORD/SROIE task. On WildReceipt TruFor ranks edits well (+0.32 AUROC over our detector), but its calibration cutoff flags only 0.4% of them, so it would need recalibration on similar images before it could route anything. Why WildReceipt is easier is not established.
"""),
])

ablations = notebook([
    md(f"""
# ForgeryLens 2: ablations and efficiency

Course deliverable 3 (AI341 brief): controlled single-factor ablations over three seeds, and an efficiency (Pareto) study with at least two strategies.

{INPUTS_NOTE}
"""),
    code(SETUP),
    md("""
## Controlled ablations

Run `receipt-ablations-v1` changes one factor at a time against the residual recipe, on the same 1,755 training tiles, 126 calibration receipts and 162 development receipts. Each arm uses seeds 17, 42 and 71 and three fixed epochs, so no arm gets a different checkpoint-selection rule. Recall and FPR are measured at each arm's calibration-derived cutoff.
"""),
    code('''abl = load("receipt-ablations-v1/summary.json")
print("Seeds:", abl["seeds"], "  cohort documents:", abl["cohort_documents"])
labels = {"residual": "Residual (reference)", "rgb": "Plain RGB (no residual boost)",
          "tail-three": "Fine-tune last 3 blocks only", "unweighted-bce": "Unweighted BCE (no class weight)",
          "symmetric-brightness": "Brightness augmentation"}
rows = []
for key, label in labels.items():
    r = abl["results"][key]
    rows.append((label, f"{r['auroc']['mean']:.4f} ± {r['auroc']['sample_sd']:.4f}",
                 f"{100 * r['recall']['mean']:.2f} ± {100 * r['recall']['sample_sd']:.2f}",
                 f"{100 * r['fpr']['mean']:.2f} ± {100 * r['fpr']['sample_sd']:.2f}"))
table(rows, ["Single change", "AUROC mean ± SD", "Recall % ± SD", "FPR % ± SD"])
assert round(abl["results"]["residual"]["auroc"]["mean"], 4) == 0.5134
assert round(abl["results"]["unweighted-bce"]["auroc"]["mean"], 4) == 0.5086'''),
    code('''fig, ax = plt.subplots(figsize=(6.5, 3))
for i, key in enumerate(labels):
    seeds = [s["auroc"] for s in abl["results"][key]["per_seed"]]
    ax.scatter([i] * len(seeds), seeds, color="#7a7a72", zorder=2)
    ax.errorbar(i, abl["results"][key]["auroc"]["mean"], yerr=abl["results"][key]["auroc"]["sample_sd"],
                fmt="o", color="#2f6f3e", capsize=4, zorder=3)
ax.axhline(0.5, color="black", linestyle="--", linewidth=1)
ax.set_xticks(range(len(labels)), [name.split(" (")[0] for name in labels.values()], rotation=20, ha="right")
ax.set_ylabel("Development AUROC")
ax.set_title("Per-seed AUROC (grey) and mean ± SD (green)")
plt.tight_layout()'''),
    md("""
**Reading.** All arms stay within about one seed SD of each other and of chance. Removing class weighting lowered AUROC in all three seeds while raising both recall and FPR, which is why the weighted loss was kept. No change is large enough to justify a different recipe; the residual recipe was chosen by a rule fixed before these runs.

## Efficiency strategies and Pareto analysis

Run `receipt-pareto-v1` compares the FP32 residual model with two efficiency strategies: **INT8 post-training quantization** and **knowledge distillation** into a much smaller PatchNet student, plus its matched hard-label control. Timing covers the whole path from file decode to JSON output, one receipt at a time on a laptop CPU, at a common budget of 40 reviews per 400 receipts.
"""),
    code('''par = load("receipt-pareto-v1/summary.json")
rows = []
for key, r in par["results"].items():
    rows.append((key, f"{r['checkpoint_mib']:.3f}", f"{r['median_ms']:.1f}", f"{r['p95_ms']:.1f}",
                 f"{r['recall']:.1%}", f"{r['fpr']:.1%}"))
table(rows, ["Design", "Size (MiB)", "Median ms", "p95 ms", "Recall", "FPR"])
print(f"\\nMedian latency target: {par['target_median_ms']} ms")
print("Dominated on size by:", {k: v for k, v in par["dominated_by"]["checkpoint_mib"].items() if v})
print("Dominated on p95 latency by:", {k: v for k, v in par["dominated_by"]["p95_ms"].items() if v})
assert round(par["results"]["residual-fp32"]["median_ms"], 2) == 156.46'''),
    code('''fig, axes = plt.subplots(1, 2, figsize=(9, 3.2), sharey=True)
for ax, metric, xlabel in ((axes[0], "checkpoint_mib", "Checkpoint size (MiB, log)"),
                           (axes[1], "p95_ms", "p95 end-to-end latency (ms, log)")):
    for key, r in par["results"].items():
        dominated = bool(par["dominated_by"][metric][key])
        ax.scatter(r[metric], 100 * r["recall"], s=60, facecolors="none" if dominated else "#2f6f3e",
                   edgecolors="#2f6f3e")
        offset = {"student": (6, 8), "distilled": (6, -14)}.get(key, (5, 5))  # the two students overlap
        ax.annotate(key, (r[metric], 100 * r["recall"]), textcoords="offset points", xytext=offset, fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel(xlabel)
axes[0].set_ylabel("Edits found at 40 reviews (%)")
fig.suptitle("Filled markers are on the measured frontier; hollow ones are dominated")
plt.tight_layout()'''),
    md("""
**Reading.** Every design found the same 21 edits at the 40-review budget, so recall cannot separate them and the trade-off is size and latency. Both PatchNet students dominate both residual variants on size. INT8 shrank the file but was *slower* end to end on this CPU and changed decisions on a full replay, so quantization is dominated here. Only the students met the 100 ms median target. Distillation itself gave no measurable recall benefit over the hard-label student.
"""),
    md("""
## Improvement: dense mask supervision

Edited receipts match their originals outside the edit mask, so each mask gives exact tile labels. The selected recipe saw one fixed-grid positive tile per pair. Run `receipt-dense-v1` keeps the network but trains on 21,051 mask-guided tiles: each edit tile is paired with the same tile from the original, plus a random genuine tile. It uses a high-pass input and scores overlapping tiles. Three seeds were locked by checkpoint digest before the test and WildReceipt splits were scored once.
"""),
    code('''dense = load("receipt-dense-v1/summary.json")
roles = {"validation": "CORD/SROIE development", "test": "CORD/SROIE test", "shifted_test": "WildReceipt"}
rows = []
for role, name in roles.items():
    m, s42 = dense["mean_over_seeds"][role], dense["seeds"]["seed-42"][role]
    low, high = s42["paired_delta_95"]
    rows.append((name, f"{m['auroc']['mean']:.3f} ± {m['auroc']['sample_sd']:.3f}",
                 f"{s42['paired_delta_vs_residual_42']:+.3f} [{low:+.3f}, {high:+.3f}]",
                 f"{m['recall_at_5pct']['mean']:.1%} / {m['fpr_at_5pct']['mean']:.1%}",
                 f"{m['gate_coverage']['mean']:.1%}", f"{m['ece']['mean']:.3f}"))
table(rows, ["Cohort", "AUROC (3 seeds)", "Seed-42 Δ vs residual-42", "Recall / FPR at 5%",
             "Coverage at 0.55", "ECE"])
print(f"Reviews per 1,000 at 1% prevalence: {dense['mean_over_seeds']['queue_per_1000']['mean']:.1f}")
assert round(dense["mean_over_seeds"]["test"]["auroc"]["mean"], 3) == 0.806
assert round(dense["mean_over_seeds"]["shifted_test"]["auroc"]["mean"], 3) == 0.565'''),
    code('''residual = [0.5126, 0.5134, 0.5015]
dense_auroc = [dense["mean_over_seeds"][r]["auroc"]["mean"] for r in roles]
dense_sd = [dense["mean_over_seeds"][r]["auroc"]["sample_sd"] for r in roles]
fig, ax = plt.subplots(figsize=(6.5, 3))
x = range(len(roles))
ax.bar([i - 0.2 for i in x], residual, width=0.4, label="Residual-42 (frozen)", color="#7a7a72")
ax.bar([i + 0.2 for i in x], dense_auroc, yerr=dense_sd, width=0.4, label="Dense, 3 seeds", color="#2f6f3e")
ax.axhline(0.5, color="black", lw=0.8, ls=":")
ax.set_xticks(list(x), list(roles.values()))
ax.set_ylim(0.4, 0.9)
ax.set_ylabel("AUROC")
ax.legend(loc="upper right", fontsize=8)
plt.tight_layout()'''),
    md("""
**Reading.** Supervising with the masks moves in-domain ranking from chance to about 0.80, and the gain holds on the retrospective test that was scored only after the lock. Coverage at the 0.55 gate rises from 0% to about 87%, and the review queue falls to about 53 per 1,000, which meets two targets that were missed before. The gain on WildReceipt is small, and the model is overconfident there (ECE 0.155), so the shifted-calibration target that the near-constant residual model passed is now missed. Overlapping tiles make scoring about 3.5× slower. The recipe came from a single-seed validation pilot.
"""),
])

robustness = notebook([
    md(f"""
# ForgeryLens 3: robustness, calibration, OOD and failure analysis

Course deliverable 4 (AI341 brief): quantified stress degradation, out-of-distribution inputs, calibration with a rejection mechanism, and failure cases.

{INPUTS_NOTE}
"""),
    code(SETUP),
    md("""
## Stress tests

Run `receipt-residual-stress-v1` applies blur, low light, JPEG compression and occlusion (random, and targeted at the edit) to the same 24 development pairs, at the frozen calibration. Changes are paired against the clean images, with 95% intervals.
"""),
    code('''stress = load("receipt-residual-stress-v1/summary.json")
names = {"clean": "Clean", "blur-1": "Blur 0.7 px", "blur-2": "Blur 1.6 px", "brightness-1": "Low light 0.85",
         "brightness-2": "Low light 0.65", "jpeg-1": "JPEG 78", "jpeg-2": "JPEG 42",
         "random-occlusion-1": "Random cover 1", "random-occlusion-2": "Random cover 2",
         "edit-occlusion-1": "Edit cover 1", "edit-occlusion-2": "Edit cover 2"}
rows = []
for key, r in stress["stress"].items():
    delta = r.get("paired_delta_95", {}).get("auroc")
    rows.append((names[key], f"{r['auroc']:.4f}", "" if delta is None else f"[{delta[0]:+.3f}, {delta[1]:+.3f}]",
                 f"{r['recall']:.1%}", f"{r['fpr']:.1%}"))
table(rows, ["Condition", "AUROC", "ΔAUROC 95% CI", "Recall", "FPR"])
assert stress["pairs"] == 24 and stress["stress"]["blur-2"]["fpr"] == 0.25'''),
    code('''keys = list(stress["stress"])
fig, ax = plt.subplots(figsize=(7, 3.2))
ax.bar(range(len(keys)), [stress["stress"][k]["auroc"] for k in keys], color="#7a7a72")
ax.axhline(stress["stress"]["clean"]["auroc"], color="#2f6f3e", linestyle="--", label="clean")
ax.axhline(0.5, color="black", linewidth=0.8, label="chance")
ax.set_xticks(range(len(keys)), [names[k] for k in keys], rotation=35, ha="right")
ax.set_ylim(0.45, 0.55)
ax.set_ylabel("AUROC")
ax.legend(frameon=False)
ax.set_title("Stress degradation on 24 development pairs")
plt.tight_layout()'''),
    md("""
**Reading.** All ten AUROC change intervals include zero: the ranking is already at chance, so there is little left to degrade. The cutoff is what moves: strong blur raised flags on genuine *and* edited receipts from 8.33% to 25%, and strong low light took both to zero.

## Out-of-distribution inputs

Screenshots, photos and unsupported form types, passed through the demo's routing policy.
"""),
    code('''rows = [(kind, r["inputs"], r["prioritize"], r["normal"], r["inconclusive"])
        for kind, r in stress["open_set"].items()]
table(rows, ["Input type", "Inputs", "Prioritized", "Normal queue", "Inconclusive"])
print("\\nInappropriately accepted:", sum(r["prioritize"] + r["normal"] for r in stress["open_set"].values()))'''),
    md("""
Every OOD input was deferred, but so was every clean receipt (coverage is 0% in-domain), so this does **not** show working OOD rejection.

## Calibration and the "not sure" mechanism

Platt scaling maps the document logit to an edit probability. Confidence is `max(p, 1 − p)`; below 0.55 the system answers *inconclusive*.
"""),
    code('''dev = load("receipt-study-v1/residual-42/metrics.json")
print(f"Development ECE {dev['reliability']['ece']:.4f}   Brier {dev['reliability']['brier']:.5f}   "
      f"constant-prevalence Brier {dev['constant_reliability']['brier']:.5f}")
fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
ax = axes[0]
ax.plot([0, 1], [0, 1], "k--", linewidth=1, label="perfect calibration")
for b in dev["reliability"]["bins"]:
    ax.scatter(b["mean_probability"], b["observed_fraction"], s=b["count"], color="#2f6f3e", alpha=0.7)
ax.set_xlabel("Mean predicted edit probability")
ax.set_ylabel("Observed edit fraction")
ax.set_title("Reliability (marker size = receipts)")
ax.legend(frameon=False)
ax = axes[1]
risk = dev["risk_coverage"]
ax.plot([r["confidence"] for r in risk], [r["coverage"] for r in risk], color="#2f6f3e")
ax.axvline(0.55, color="black", linestyle="--", linewidth=1, label="0.55 gate")
ax.set_xlabel("Confidence threshold")
ax.set_ylabel("Coverage (share answered)")
ax.set_title("Coverage falls to 0% at the gate")
ax.legend(frameon=False)
plt.tight_layout()
assert round(dev["reliability"]["ece"], 4) == 0.0080'''),
    md("""
**Reading.** ECE is low (0.008) only because every probability sits near 0.5, where the balanced label rate also sits: all 400 receipts fall in two adjacent bins. Brier is no better than always predicting 0.5. The rejection mechanism works as designed, but at the 0.55 gate it defers every development receipt, so low ECE here is not evidence of useful confidence.

## Explainability and shortcut checks

The highlighted tile is the highest-scoring tile. Run `receipt-explain-v1` tests whether that tile actually drives the score by greying it out and comparing with a matched off-mask deletion.
"""),
    code('''explain = load("receipt-explain-v1/summary.json")
f = explain["faithfulness"]
low, high = f["paired_advantage_95"]
print(f"Documents: {f['matched_documents']}   highlight deletion lowered the score more in {f['top_wins']} "
      f"(control {f['control_wins']}, ties {f['ties']})")
print(f"Mean paired advantage: {f['mean_paired_advantage']:.4f} logits [{low:.4f}, {high:.4f}]")
assert (f["top_wins"], f["matched_documents"]) == (48, 48)
print(json.dumps(explain["background_control"], indent=1)[:600])'''),
    md("""
The highlight is *faithful* (it influences the score) but that does not make it *correct*: it often misses the edit (top tile hit the edit on 14.5% of edited development receipts). A background-only control scored genuine receipts high enough to raise false flags, a sign of non-edit cues.

## Five failure cases

Each case was replayed independently (`results/receipt-explain-v1/case-probe-verification.json`). Logits are from [the explainability report](../docs/RECEIPT_EXPLAINABILITY.md); the frozen cutoff is 1.431.
"""),
    code('''verification = load("receipt-explain-v1/case-probe-verification.json")
assert verification["status"] == "passed" and verification["independent_case_replays"] == list("ABCDE")
cases = [
    ("A", "False flag on a genuine receipt",
     "Deleting the top tile moved the logit 1.858 → 1.750, still above the cutoff",
     "Several genuine tiles score high",
     "Mine genuine receipts with multiple high tiles; measure FPR at matched recall"),
    ("B", "Background drives the score", "Genuine background alone scored 1.730; the matched edit site 1.341",
     "Off-edit texture outranks the edit", "Penalize off-edit tiles; recheck the 2/24 background false flags"),
    ("C", "Grid placement", "Shifting the tile grid moved a missed edit 0.347 → 0.615; top tile still missed",
     "Edit split across tile borders", "Overlapping tiles; compare with 29/200 localization hits and p95 latency"),
    ("D", "Edit seen but not scored", "Top tile covered 2,294 edited pixels; even top-1 pooling gave 0.337",
     "Weak tile-level signal for this edit", "Stronger paired supervision; count localized misses"),
    ("E", "Elongated edit", "Restoring 1,176 edited pixels lowered the score 0.368 → 0.289",
     "Thin edits span several tiles", "Adjacent-tile aggregation; track FPR and recovered edits"),
]
table(cases, ["Case", "Failure", "Evidence", "Likely cause", "Proposed fix"])'''),
])

OUT.mkdir(exist_ok=True)
for name, nb in (("01_data_and_baseline", data_baseline), ("02_ablations_and_efficiency", ablations),
                 ("03_robustness_calibration_failures", robustness)):
    nbformat.write(nb, OUT / f"{name}.ipynb")
    print("wrote", name)
