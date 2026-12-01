# ForgeryLens release-readiness checklist

## Receipt Studio release

| Check | Status |
| --- | --- |
| Static export, keyboard controls, reduced motion and static content without JavaScript | Passed locally. Playwright covered 1440, 768 and 390 px in both themes. CI builds the export and runs `tests/browser_smoke.py` on it. |
| Local Lighthouse | Desktop 99 performance and 100 accessibility. Mobile 83 performance and 100 accessibility, with mobile below the 90 target. Rechecked 1 December 2026 (Lighthouse 12.8, mobile, median of three, export served with compression): **93** with DevTools throttling (89 before the Phase 3 changes) and **91** with simulated throttling (89 before). Blocking time fell from 398 to 272 ms. Recheck on the deployed Worker. |
| Mobile scrolling | Emulated Chromium checks passed. Physical-phone verification is pending. |
| Cloudflare | Production deployment and hosted smoke test have yet to be verified. Run `python tests/browser_smoke.py https://patient-cake-9531.marboo786.workers.dev/` after deploying. |

After deployment, load the [Worker](https://patient-cake-9531.marboo786.workers.dev/) in dark and light mode at desktop and mobile widths. Replay a saved specimen, inspect the tile overlay, and try an unsupported PDF. Open interactive charts and adjust the development threshold. With JavaScript disabled, check that results, method and limits remain readable.

[Archived Phase H container gate](history/PHASE_H_RELEASE.md)
