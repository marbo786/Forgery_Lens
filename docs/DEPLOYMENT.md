# Deploy ForgeryLens

The Receipt Studio is a static Next.js export for Cloudflare Workers. The earlier FastAPI demos have separate [release profiles](history/DEPLOYMENT_GUIDE.md).

## Update the existing Cloudflare Worker

Build from the repository root. The build copies the checked-in result JSON and needs neither the private research artifacts nor an inference service. The studio has no live mode.

Bash

```bash
npm --prefix web/frontend ci
export NEXT_TELEMETRY_DISABLED='1'
npm --prefix web/frontend run build
npx wrangler login
npx wrangler deploy --config web/frontend/wrangler.jsonc
```

PowerShell

```powershell
npm --prefix web/frontend ci
$env:NEXT_TELEMETRY_DISABLED = '1'
npm --prefix web/frontend run build
npx wrangler login
npx wrangler deploy --config web/frontend/wrangler.jsonc
```

Use the Cloudflare account that owns `patient-cake-9531`. After deploying, run the [Receipt Studio smoke test](RELEASE_READINESS_CHECKLIST.md#receipt-studio-release) on the [existing Worker URL](https://patient-cake-9531.marboo786.workers.dev/). [Cloudflare static asset deployment](https://developers.cloudflare.com/workers/static-assets/get-started/)

## Cloudflare dashboard upload

The export includes `_headers`, copied from `web/frontend/public/_headers`, which sets the studio's Content-Security-Policy and other security headers on Cloudflare. CI serves the export with those headers and fails on any CSP violation, so change the policy there rather than in the dashboard.

The static uploader expects `index.html`, `_next/`, `data/` and `_headers` at the archive root. Package the build output without the Wrangler configuration, source code, audit reports, or enclosing `out/` directory.

```sh
python -c "import shutil; shutil.make_archive('ForgeryLens-Cloudflare-Static-Upload', 'zip', 'web/frontend/out')"
```

The dashboard's **Create an app** flow creates a new Worker. For an update that retains the existing URL, use the Wrangler workflow above.

## Historical model API

Build from the project root with `docker build -t forgerylens .` and run with `docker run --rm -p 8000:8000 forgerylens`. The container serves only the API, with the aggregate experiment artifacts and the historical NumPy model. It has no web pages. The Render Blueprint targets a Docker web service and checks `/api/v1/ready`. Use an authorized Render account, import the repository, and verify that the image starts and loads a model.

Run `python tests/smoke.py https://your-host --image web/specimens/edited.png`. This requires a real model response and checks the service index and readiness. The bundled model produces research scores for the demo specimens and returns inconclusive for unfamiliar documents.

A free Render service can sleep during inactivity. Check resume time and steady-state behavior before a live demo. Test provider request limits with representative images.

## Adapter selection and request limits

Leave `FORGERYLENS_ADAPTER` unset to discover the bundled model in `release/`. The allowlist accepts `api.signal:create_predictor`. An explicitly empty value disables the analyzer. A factory outside the allowlist leaves the model unavailable and readiness returns HTTP 503.

The historical analyzer rate-limits per client and serializes scoring through a bounded, timed queue. The limiter and queue live in each worker.

By default the client is the direct TCP peer. Behind a reverse proxy (Render included), every visitor then shares the proxy's address and one 30-requests-per-minute budget. To key on real clients, set `FORGERYLENS_TRUSTED_PROXY_HOPS` to the number of proxies that each append an entry to `X-Forwarded-For`. The service then uses the entry that many places from the right and ignores anything further left, which the client controls. Count only proxies you have confirmed:

- Setting it too low keys on a proxy address, which is today's behaviour.
- Setting it too high lets clients choose their own key and bypass the limit.

Confirm the count by logging the raw `X-Forwarded-For` header from a test request, then add the variable to `render.yaml`. Do not also enable Uvicorn's `--forwarded-allow-ips`, because it would rewrite the peer a second time.

Use `FORGERYLENS_EXPERIMENTS_DIR` to point to approved, measured JSON artifacts. Summary, robustness, ablations and calibration files require a nonempty `run_id`. The [API contract](API_CONTRACT.md) describes accepted image formats and retry responses.

- [Render free service limits](https://render.com/docs/free)
