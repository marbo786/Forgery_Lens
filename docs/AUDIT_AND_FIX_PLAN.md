# ForgeryLens audit and fix plan

Audit date: 1 December 2026, against `main` at `8024d9a`.

## How this was checked

| Check | Result |
| --- | --- |
| `ruff` with the repo's rules (`E9,F63,F7,F82`) | Passes |
| `ruff` with broader rules (`E,F,W,B,UP,SIM`) | 1,362 findings, mostly line length; 33 `zip()` without `strict`, 8 late imports |
| `pytest` (Python 3.12, torch 2.12) | 87 passed, 2 skipped (private artifacts missing) |
| Coverage of `api` + `research` | 37% overall. `api/receipt_preview.py` is **0%**, and 26 research modules are 0% |
| Frontend `npm ci`, `typecheck`, `npm audit` | Pass, 0 vulnerabilities |
| Frontend `next build` | Passes, but fails when `NODE_OPTIONS` holds flags that worker threads reject (caused by `experimental.workerThreads`) |
| Markdown relative links | 1 broken: README hero image `docs/figures/studio-hero.png` does not exist |

## Progress

| Item | Status |
| --- | --- |
| Phase 1 (1.1–1.8) | **Done.** For 1.2 the endpoint was removed, not tested (see 3.1); its payload moved to `FrozenReceiptDemo.analyze()`, which now has a contract test. |
| 3.1 Live mode | **Done: removed.** Live mode is gone from the studio, and `/api/v1/receipt/analyze` and `api/receipt_preview.py` are deleted. This also retires 2.2 and the API half of 2.3. |
| Phase 2 | **Done**, with two limits. **2.1:** the code and tests for trusted proxy hops are in, but `FORGERYLENS_TRUSTED_PROXY_HOPS` stays 0 (today's behaviour) until someone confirms Render's `X-Forwarded-For` chain; see [deployment](DEPLOYMENT.md#adapter-selection-and-request-limits). **2.3:** the frozen reference-comparison decoder is deliberately left alone because its source is hash-locked. 2.7's hashed lock is `api/requirements.lock`, which the Docker image installs with `--require-hashes`. |
| Phase 3 | **Done except 3.6.**
- **3.3:** mobile Lighthouse went from 89 to 93 (DevTools throttling) and from 89 to 91 (simulated). The hero intro is CSS, GSAP loads lazily, Lenis is skipped on touch devices, and the display font is WOFF2.
- **3.4:** the page's build-time imports are the single data source.
- **3.5:** ESLint (Next + full jsx-a11y) and Vitest run in CI. The unused Button stack and `@gsap/react` are removed.
- **3.6:** physical-phone and hosted checks need a deploy and a real device. |
| Phase 4 | **Done**, with two limits.
- **4.1:** `scripts/setup.py` falls back to PyPI when the PyTorch CPU index is unreachable.
- **4.2:** every torch- or scikit-learn-dependent test module skips itself when the package is missing; there is a new `make test-api`.
- **4.3:** a synthetic end-to-end test runs protocol → full 15-run study → retrospective. The stress sweep, INT8 comparison, distillation, ranking pilot and case report run the same way. Coverage is 37% → 48% with the private files present, with a CI floor at 45%. The other experiment scripts still need similar tests to reach 60%.
- **4.4:** a test checks that every pin agrees across `constraints.txt`, `pyproject.toml` and all requirements files.
- **4.5:** ruff enforces `E,F,W,B` at 120 columns. Long lines are not enforced in `research/`, to avoid rewriting the code of record, and the three hash-locked files are exempt. `zip()` calls are strict: one intentional truncation was made explicit.
- **4.6:** the docs have one status page and a complete index; the historical benchmark moved to `history/`.
- **4.7:** CI runs the API tests on Python 3.10 and 3.13. |
| Phase 6 | **Partly done (5–6 Dec 2026).** 6.1, 6.5 and part of 6.3 and 6.4 are covered by the dense detector (0.806 test AUROC). The follow-ups are recorded in 6.7 and 6.8: a TruFor ensemble (negative) and two latency changes (stride 112: 144 ms, −0.057 AUROC; int8: not adopted). 6.2 and 6.6 are open. |
| 3.2 Old UIs | **Done: retired.** `web/public` and `archive/next-shell` are deleted, and FastAPI serves only the API. Specimens moved to `web/specimens/`, and the local-only reference studio to `web/reference/`. |

Severity: **H** = broken or misleading now, **M** = real weakness, **L** = cleanup.
Tag **[WS]** = needs the original workspace (`data/`, `artifacts/`, checkpoints).

---

## Phase 1: Fix what is broken or misleading (no workspace needed)

| # | Sev | Problem | Fix |
| --- | --- | --- | --- |
| 1.1 | H | README's top image `docs/figures/studio-hero.png` is missing, so the README opens with a broken image. | Take a screenshot of the studio with Playwright and commit it, or remove the tag. |
| 1.2 | H | The live-studio endpoint `/api/v1/receipt/analyze` (`api/receipt_preview.py`) has **no tests at all**. | Add ASGI tests that monkeypatch `detector()` with a randomly initialized `Detector`: happy path, each `unsupported_input` reason, 413, 408 timeout, busy 429, non-finite score 500, response shape matching `lib/receipt-client.ts`'s `parseResult`. |
| 1.3 | H | CI never builds or typechecks the Next.js studio, even though it is the deployed site. `browser_smoke.py` only tests the old `web/public` UI. | Add a `frontend` job: `npm ci`, `npm run typecheck`, `npm run build`, then a Playwright smoke test on `out/` (load the page, replay a saved specimen, reject a PDF, check that the page works without JS). |
| 1.4 | H | The docs contradict each other. `PROJECT_STATUS.md` points to `forgerylens.onrender.com/studio` and says "Seventeen tests passed". README points to Cloudflare. `IMPLEMENTATION_PLAN.md` says Node 24 / Python 3.10. | Do one pass so every doc names the same live URL, the same test count (or none) and the same toolchain. |
| 1.5 | M | `experimental.workerThreads: true` in `next.config.ts` makes the build fail in some environments. | Remove it. A small static export doesn't need it. |
| 1.6 | M | `gsap` is the only dependency with a caret range (`^3.15.0`). Every other one is pinned exactly. | Pin it exactly. |
| 1.7 | M | `npm run demo` runs `npm ci` every time, so each start reinstalls `node_modules`. | Make `demo` run only `dev`. Install once with `npm ci` (document it, or add a `setup` script). |
| 1.8 | L | FastAPI reports app version `1.0`, but `pyproject.toml` says `0.1.0`. | Read the version from one place. |

## Phase 2: Backend hardening and de-duplication

| # | Sev | Problem | Fix |
| --- | --- | --- | --- |
| 2.1 | H | **The rate limit is effectively global behind a proxy.** `check_rate` keys on `request.client.host`. On Render (and any reverse proxy), every user shares the proxy's IP, so 30 requests a minute is the limit for the whole site. The test `test_rate_limit_..._ignores_forwarding_header` enshrines this. | Run uvicorn with `--proxy-headers --forwarded-allow-ips` set to the platform's proxy range, configured by env var. Keep the current behaviour when the proxy isn't trusted. Update the test to cover both cases. |
| 2.2 | H | `/api/v1/receipt/analyze` has no per-client limit, queue or capacity headers. It only has one global `asyncio.Lock` that returns 429 to everyone while any single upload is streaming (30 s timeout). One slow client blocks everyone. | Reuse `AnalysisAdmission` (per-client rate, bounded queue, `Retry-After`). Read the body *before* taking the worker slot so slow uploads don't hold it. |
| 2.3 | M | Image decoding and validation are copied three times: `api/main.decode_document`, `api/receipt_preview.decode`, `research/receipt/demo.decode_upload`. Receipt scoring and calibration are copied twice (`score_receipt` vs `FrozenReceiptDemo.score`). The copies have already drifted: different exception sets and messages. | Have one `decode_image()` and one `score()` that returns tiles plus the result. Have the API and Streamlit call it. |
| 2.4 | M | The dependency direction is inverted. `research/{train,export,diagnose,patch_probe,reference_siamese}.py` import a PyTorch model from `api/network.py`, so the API package holds a torch module that the API's own requirements don't install. | Move `api/network.py` to `research/networks.py` (or a small shared package) and leave the API free of torch. |
| 2.5 | M | The main site has no security headers. Only the local reference studio sets a CSP. | Add middleware for CSP, `X-Content-Type-Options`, `Referrer-Policy` and `frame-ancestors`. Set the same headers for the Cloudflare static export (`_headers` file or Worker config). |
| 2.6 | M | No logging is configured. `log.exception` goes to the uvicorn default with no request id. Access logs are disabled (fine for privacy), but that leaves nothing to observe. | Use a minimal structured logger with `analysis_id`, status, latency and no image data. |
| 2.7 | L | Dockerfile: base image not pinned by digest, no `HEALTHCHECK`, `pip install` without `--require-hashes`. | Pin the digest, add the healthcheck, and optionally generate a hashed lock with `pip-compile`. |
| 2.8 | L | `B023` warnings: closures over loop variables in `research/receipt/model.py:110` and `integrity_audit.py:147`. They are safe today because the closures are called immediately, but they are fragile. | Pass the value as a default argument. Turn on the `B` rules in ruff. |

## Phase 3: Frontend

| # | Sev | Problem | Fix |
| --- | --- | --- | --- |
| 3.1 | H | **"Live detector" mode can't work in production.** It needs `NEXT_PUBLIC_FORGERYLENS_API_URL` pointing at a backend that serves `/api/v1/receipt/analyze`. The only deployed backend (Render, `render.yaml`) runs the historical NumPy model, without the receipt router or weights, and with CORS closed. | Decide: either (a) deploy a receipt backend (needs weights **[WS]**, see 5.3), or (b) remove or hide live mode and say so. Don't ship UI that can't work. |
| 3.2 | M | There are three frontends. The Next.js studio (Cloudflare) is current. `web/public` is the old vanilla-JS studio, still served by the FastAPI app at `/` and still the only UI that CI tests. `archive/next-shell` is a retired version. | Make the Next.js studio the only public UI. Have FastAPI serve only the API (plus the opt-in local reference studio), and delete `archive/next-shell`; git history keeps it. Move the specimen PNGs that `demo.tsx` imports via `../../public/` into `web/frontend`. |
| 3.3 | M | Mobile Lighthouse performance is 83 against a target of 90 (release checks in `PROJECT_STATUS.md`). The page ships three animation libraries (framer-motion, gsap and lenis), and the largest chunk is 492 KB (recharts). | Use one animation library (or CSS only), lazy-load recharts only when the charts open (already partly done), and drop lenis smooth scrolling on touch devices. Re-measure. |
| 3.4 | M | `results.json` is imported at build time (`page.tsx`) **and** fetched at runtime (`readResults` in `chart-explorer`). That is two sources of truth, and the runtime one is validated only shallowly. | Use the build-time import only, with a typed loader. |
| 3.5 | M | No ESLint, no unit tests and no a11y checks for the frontend. | Add `next lint` (or eslint + `jsx-a11y`) and a few Vitest tests for `receipt-client.ts` (`parseResult`, `validateFile`), and run them in CI. |
| 3.6 | L | Physical-phone scroll verification and the hosted Cloudflare smoke test are still open on the checklist. | Do them after 3.3. |

## Phase 4: Tooling, tests and repository hygiene

| # | Sev | Problem | Fix |
| --- | --- | --- | --- |
| 4.1 | M | `scripts/setup.py` hard-codes `download.pytorch.org`. When that host is blocked or down, setup fails outright and nothing installs. | Fall back to PyPI wheels, or install torch as an optional extra after the rest. |
| 4.2 | M | Without torch, 14 test modules fail **at collection**, including ones that only test API code. You can't run the API tests on a light machine. | Use `pytest.importorskip("torch")` in torch-dependent modules, and add a `make test-api` target that runs without torch. |
| 4.3 | M | The research CLIs are mostly untested: 26 modules at 0%, including `study.py`, `retrospective.py`, `forms.py` and `ablations.py`. These produced the published numbers. | Add a tiny synthetic fixture dataset (about 8 generated receipt pairs with masks) and end-to-end smoke tests for `protocol → study → retrospective` using a randomly initialized model. Set a coverage floor in CI (for example 60%, then raise it). |
| 4.4 | M | Dependencies are spread across `pyproject.toml` (unpinned), `constraints.txt`, `api/requirements*.txt` and three `research/requirements*.txt`. They can drift. | Use `pyproject.toml` as the single source, with one generated lock per profile (api, research, dev), and check in CI that they agree. |
| 4.5 | M | Lint selects only syntax errors (`E9,F63,F7,F82`). It misses unused imports and variables (`F401`/`F841`), bugbear issues and `zip` strictness. | Widen to `E,F,W,B` with a sensible line length, fix or ignore findings once, and enforce from then on. |
| 4.6 | L | There are 24 top-level docs plus 13 history docs, with a lot of overlap (status, plan, checklist, guide). | Merge into README, `docs/` (model card, results, reproduction, deployment, API) and `history/`. Delete stale plans. |
| 4.7 | L | CI only runs on Python 3.12, but the project claims `>=3.10`. | Add a 3.10 and 3.13 matrix for the light test set, or raise `requires-python`. |

## Phase 5: Reproducibility and private artifacts [WS]

These steps need the original workspace folder connected.

| # | Sev | Problem | Fix |
| --- | --- | --- | --- |
| 5.1 | H | The two skipped tests (`test_receipt_demo.py`) are the only checks that the frozen model reproduces its saved development scores, and they have never run in CI. | Run them against the workspace. Record a checksum manifest (`artifacts/MANIFEST.sha256`) for every file the published results depend on. <br>**Done (5 Dec 2026).** Both artifact tests ran and passed; the full suite gave 108 passed, 0 skipped. All 8 private sources match the digests in `results.json`. Hashes, including the checkpoint and calibration table, are in `artifacts/MANIFEST.sha256` and [`results/private-artifacts.sha256`](../results/private-artifacts.sha256). |
| 5.2 | H | The provenance in `web/frontend/data/results.json` and `sample-results.json` points at `artifacts/...` paths that aren't in the repo, so the studio's numbers can't be regenerated from the repo. | With the workspace, rerun `web/frontend/scripts/export-results.py` and `export-specimens.py`, confirm the output is byte-identical, and add a CI check that compares its digest to `results/`. <br>**Done (5 Dec 2026).** Every published number regenerates exactly. `results.json` had also recorded the digests of two prose documents, so editing them made it look changed; it now fingerprints evidence files only, and the export is byte-identical. `tests/test_published_results.py` checks those digests against `results/` in CI and reruns both exporters when the private files are present. Specimen scores may differ between CPUs by up to 1e-5 (observed: 2.3e-7); decisions and tiles must match exactly. |
| 5.3 | M | MobileNetV3 weights aren't distributable (CC BY-NC-SA). Without them, live scoring and the reproduction tests are impossible for anyone else. | Publish the checkpoint and calibration on Hugging Face under CC BY-NC-SA 4.0 with a model card, then have the API download and verify it by SHA-256 at startup. Alternatively, document clearly that it stays private. <br>**Decided for now: private.** Nothing is published. `residual-42/model.pt` is 3,830,179 bytes (3.65 MiB), and AIForge-derived weights inherit CC BY-NC-SA 4.0. See [checkpoint provenance](SINGLE_IMAGE_REPRODUCTION.md#pretrained-checkpoint-provenance). |
| 5.4 | M | Training seeds only `torch.manual_seed`. There is no NumPy seed, no deterministic-algorithm flag, and `torch.set_num_threads` is set only in `__main__`. The checkpoint is simply the final epoch, with no validation-based selection. | Add a `seed_everything()`, `torch.use_deterministic_algorithms(True)` for CPU runs, and record the seeds in `fit.json`. Selecting by validation is a protocol change, so pre-declare it (see Phase 6). <br>**Done (5 Dec 2026), except checkpoint selection.** `research/seeding.py` seeds Python, NumPy and PyTorch, turns on deterministic algorithms and sets the thread count; `fit.json` records the seed and the flag. A test checks that the same seed gives identical weights. Choosing a checkpoint by validation is still a Phase 6 protocol change. |
| 5.5 | M | The full-cohort TruFor run (Colab notebook / `trufor_full.py`) was started but has no results in `results/`. The project's own audit says further model work should wait on this result. | Finish or resume it from the workspace CSVs, then commit the aggregate metrics to `results/trufor-full-v1/`. <br>**Done (5 Dec 2026), for the receipt splits.** All 3,804 receipts are scored: 3,694 up to 4.2 megapixels on the local CPU, and the 110 larger ones on a Colab NVIDIA L4, which resumed the same score files (two of those fell back to CPU). Each split's provenance records how many rows came from each run. AUROC with 95% source-group bootstrap intervals: validation 0.512 [0.498, 0.525], test 0.505 [0.496, 0.513], WildReceipt 0.819 [0.805, 0.832]. Against residual-42 on the same documents, the paired AUROC difference is −0.001 [−0.017, 0.014], −0.009 [−0.021, 0.001] and +0.318 [0.304, 0.331]. So TruFor is no better than chance in-distribution, but clearly separates WildReceipt edits. Its calibration cutoff does not carry over: at that cutoff it flags 0.4% of WildReceipt edits. XFUND was not scored. On this CPU, 8 panel images matched the official scores within 2.6e-5, just outside the strict 2e-5 panel check, which was left unchanged. [Metrics](../results/trufor-full-v1/) |

## Phase 6: The model itself (research)

The detector scores AUROC 0.50–0.53 everywhere. Its localization is poor (top tile hits the edit 14.5% of the time, mean IoU 0.0165), and the 0.55 confidence gate gives **0% coverage** in-domain, so every receipt is "Inconclusive". The engineering is solid; the model doesn't work yet. Per the project's own audit, make this decision **after 5.5**. Each item below is a hypothesis to pre-register, not a guaranteed fix.

| # | Observation in the code | Candidate change |
| --- | --- | --- |
| 6.1 | `training_data()` uses **one** positive tile per pair (the one with the most edit overlap) and **one** hard negative. Most of the edit signal and data is thrown away. | Train on every tile that overlaps the mask above a threshold, and sample several negatives. <br>**Done (5 Dec 2026)** in `research/receipt/dense.py`: 12 jittered edit tiles per pair, each with the matching original tile and a random genuine tile. CORD/SROIE AUROC rose to about 0.80 over three seeds. [Result](NEXT_EXPERIMENTS.md#dense-mask-supervised-detector) |
| 6.2 | Supervision is a per-tile binary label, even though pixel masks exist. | Add a dense segmentation head (mask-supervised), and pool the predicted map for the document score. |
| 6.3 | The "residual" boost is a 3×3 box-filter high-pass on ImageNet-normalized RGB. Forensic traces mostly sit in noise and compression statistics. | Try SRM or Bayar constrained-conv noise streams, or JPEG/DCT features, following TruFor's Noiseprint++ idea if 5.5 shows TruFor holds up on WildReceipt. <br>**Partly done:** the dense detector reads a 5×5 high-pass residual on raw pixels. SRM, Bayar and DCT streams are untried. |
| 6.4 | Training runs 3 epochs with fixed learning rates, no augmentation and no early stopping. | Use a longer schedule with cosine decay, compression and resize augmentation (which also targets the blur/JPEG stress failure), and validation-based stopping. <br>**Partly done:** the dense detector trains six epochs with a one-cycle schedule, flips and rotations. Compression and resize augmentation and validation-based stopping are untried. |
| 6.5 | The confidence gate (0.55) and the review cutoff were frozen on a model that can't reach them. | Once a model ranks better than chance, recalibrate the routing policy on calibration data and report risk-coverage curves. Keep the current lock for the historical result. <br>**Done for the dense detector:** each seed is recalibrated on calibration; it meets the coverage and queue targets but not accepted error. |
| 6.6 | Fresh, source-disjoint evaluation is pending (`FRESH_SHIFT_EVALUATION.md`). | Keep it as the gate for any new claim, using the intake protocol already written there. |
| 6.7 | Dense (CORD/SROIE 0.806) and TruFor (WildReceipt 0.819) are each strong on one corpus. | Combine their scores. <br>**Done (6 Dec 2026), negative.** The equal-weight mean of calibration-standardized logits scored 0.680 test and 0.739 WildReceipt AUROC, below the better single model on each. A fitted stack ignores TruFor. Combining them needs labelled shifted-corpus receipts. [Result](NEXT_EXPERIMENTS.md#trufor-ensemble) |
| 6.8 | The dense detector takes 551 ms per receipt against a 100 ms target. | Coarser stride, then int8. <br>**Done (6 Dec 2026).** A 112 px stride gives 144 ms at 0.749 test AUROC (−0.057). Int8 at that stride saves 12% more and costs 0.016 AUROC on a validation pilot, so it is not adopted. A smaller or distilled backbone is the remaining option and needs new training. [Stride](NEXT_EXPERIMENTS.md#dense-detector-at-a-112-px-stride) · [Int8](NEXT_EXPERIMENTS.md#int8-dense-detector-at-a-112-px-stride-negative-pilot) |

---

## Suggested order

1. **Now, in this repo:** 1.1–1.8, 2.1–2.8, 3.4, 3.5, 4.1–4.5. About 2–3 days of work, all testable here.
2. **Decision needed from you:** 3.1 (deploy a live backend or drop live mode) and 3.2 (retire the legacy UI).
3. **After you connect the workspace:** 5.1–5.5.
4. **Research:** Phase 6. The TruFor full-cohort result it was waiting on is in (5.5): chance in-distribution, 0.82 AUROC on WildReceipt. The dense detector, the ensemble and the latency studies are done (6.1, 6.7, 6.8). Next come a labelled shifted-corpus calibration slice, a lighter dense backbone, and the fresh cohort (6.6).
