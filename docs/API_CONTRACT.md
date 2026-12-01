# ForgeryLens API contract

The FastAPI service (`api/main.py`) serves only the API. The receipt studio is a separate static site that replays saved results and never calls this service. `GET /` returns the service name, version, and links to `/docs` and the studio.

## Current interfaces

`POST /api/v1/analyze` accepts raw JPEG, PNG, or WebP bytes. The bundled model scores its fictional-specimen allowlist. Its `Analysis` response includes `analysis_id`, `model_version`, `decision` (`no_strong_evidence`, `suspicious`, or `inconclusive`), nullable `predicted_class`, `calibrated_probability` and `uncertainty`, normalized `regions`, nullable bounded row-major `heatmap`, `warnings`, `inference_ms`, `image_width`, `image_height`, and `rejected`. Its timer starts after decoding. Its heatmap and regions come from the historical model.

The historical analyzer returns HTTP 429 with `Retry-After` when the client's request window is exhausted. A full queue or an expired queue wait returns HTTP 503 with `Retry-After`. A timed-out or interrupted upload returns HTTP 408. Oversize uploads return HTTP 413. Unsupported and animated images return HTTP 415.

`GET /api/v1/health` reports model readiness. `GET /api/v1/ready` returns 503 when the model is unavailable. `GET /api/v1/model-info` reports availability, version, scope, and input limits. `GET /api/v1/experiments/{section}` returns `{status, artifact}` for `summary`, `calibration`, `robustness`, or `ablations`; the default source is the historical `release/` directory.

`POST /api/v1/compare` takes multipart `reference` and `candidate` images in opt-in loopback research mode. It returns an SSIM decision, reason, score, threshold, policy version, alignment, and timing, with previews and raster metadata when alignment is supported.

In the same loopback research mode, `GET /studio` (and `/studio/compare`) serves the reference comparison page and `/assets/` serves its files from `web/reference/`. Requests from other hosts get 404, and the public profile serves neither.

`research/receipt/demo.py` runs the frozen `receipt-preview-v1` policy locally in Streamlit. There is no HTTP endpoint for the frozen receipt detector.

## Headers and logging

Every response carries `X-Request-ID`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` and `X-Frame-Options: DENY`. JSON responses also send `Content-Security-Policy: default-src 'none'`. `/docs` keeps FastAPI's defaults so Swagger UI can load, and the reference studio page sets its own policy. Cross-origin clients can read `Retry-After` and `X-Request-ID`.

The service writes one JSON line per request to the `forgerylens.access` logger: request id, method, path, status and latency. It never logs client addresses, query strings, headers or image data. `FORGERYLENS_LOG_LEVEL` (default `INFO`) controls the `forgerylens` loggers.

Image validation is shared by the API and the Streamlit demo (`api/imaging.py`). Empty uploads return 400, oversize ones 413, and unreadable, unsupported or animated images 415. The frozen reference comparison keeps its own hash-locked decoder.

## Saved receipt result format

The studio replays `web/frontend/data/sample-results.json`, which `web/frontend/scripts/export-specimens.py` generates from the fictional specimens in `web/specimens/` with `FrozenReceiptDemo.analyze()`. Each specimen entry holds the image `sha256` and a `result` of this shape, validated in the browser by `web/frontend/lib/receipt-client.ts`:

```ts
type Bounds = { x: number; y: number; width: number; height: number };
type Tile = Bounds & { logit: number };

type ReceiptResult =
  | {
      outcome: 'analyzed';
      analysis_id: string;
      model_version: string;
      policy_version: string;
      decision: 'prioritize_review' | 'normal_queue' | 'inconclusive';
      calibrated_probability: number;
      confidence: number;
      advice: string;
      inference_ms: number;
      image_width: number;
      image_height: number;
      top_tile: Bounds;
      tiles: Tile[] | null;
    }
  | {
      outcome: 'unsupported_input';
      reason: 'unreadable' | 'unsupported_format' | 'animated' | 'too_large' | 'empty';
      advice: string;
    };
```

- The calibrated probability, confidence (`max(p, 1 - p)`), decision and advice come from the saved checkpoint and frozen policy. An analyzed receipt can be inconclusive and still contain evidence. `unsupported_input` is produced in the browser when a local preview fails file validation. Open-set document rejection remains unvalidated.
- Bounds are fractions of the EXIF-oriented image, with the origin at top left, using the actual inference tile geometry including edge tiles and overlaps. A tile logit is an uncalibrated model score that the studio shades for the overlay.
- `inference_ms` is the recorded local scoring time after decoding, excluding first-call warm-up.
- A user's own image in the studio is only previewed in the browser. It is never uploaded or scored.
