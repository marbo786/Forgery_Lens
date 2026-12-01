"""Exercise the static receipt studio export (web/frontend/out) in Chromium.

Serves the export on a local port unless a URL is given:
    python tests/browser_smoke.py web/frontend/out
    python tests/browser_smoke.py https://example.workers.dev/
"""

import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "web" / "specimens" / "original.png"


def site_headers(folder):
    """Headers from the export's Cloudflare `_headers` file that apply to every path (`/*`)."""
    rules, active = [], False
    path = folder / "_headers"
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else ():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            active = line.strip() == "/*"
        elif active:
            name, _, value = line.strip().partition(":")
            rules.append((name.strip(), value.strip()))
    return rules


class QuietHandler(SimpleHTTPRequestHandler):
    extra_headers = ()

    def end_headers(self):
        for name, value in self.extra_headers:
            self.send_header(name, value)
        super().end_headers()

    def log_message(self, *args):
        pass


class QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass  # the browser closing a connection mid-transfer is not a test failure


@contextmanager
def served(target):
    if target.startswith(("http://", "https://")):
        yield target
        return
    folder = Path(target).resolve()
    if not (folder / "index.html").is_file():
        raise SystemExit(f"{folder} has no index.html. Run `npm --prefix web/frontend run build` first.")
    handler = type("SiteHandler", (QuietHandler,), {"extra_headers": tuple(site_headers(folder))})
    server = QuietServer(("127.0.0.1", 0), partial(handler, directory=str(folder)))
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()


def check_studio(browser, url):
    page = browser.new_page(viewport={"width": 1360, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text)
            if message.type == "error" and "Content Security Policy" in message.text else None)
    page.goto(url)
    expect(page).to_have_title("ForgeryLens | Receipt review")
    page.locator("#demo").scroll_into_view_if_needed()
    samples = page.get_by_role("group", name="Choose a fictional receipt")
    samples.get_by_role("button", name="Edited").click()
    findings = page.get_by_role("complementary", name="Receipt findings")
    expect(findings).to_contain_text("Saved model output")
    expect(findings.get_by_role("meter", name="Estimated edit probability")).to_be_visible()
    expect(page.get_by_role("button", name="Live detector")).to_have_count(0)

    upload = page.get_by_label("Choose a receipt image")
    upload.set_input_files({"name": "claim.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.7"})
    expect(findings).to_contain_text("Unsupported input")
    upload.set_input_files(str(SPECIMEN))
    expect(findings).to_contain_text("Preview only")

    page.set_viewport_size({"width": 360, "height": 780})
    assert page.evaluate("document.documentElement.scrollWidth") <= 360, "horizontal overflow at phone width"
    assert not errors, errors
    page.close()


def check_without_javascript(browser, url):
    context = browser.new_context(java_script_enabled=False)
    page = context.new_page()
    page.goto(url)
    for heading in ("How it works", "Research results", "Limits"):
        expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
    context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", help="static export folder or deployed URL")
    parser.add_argument("--chrome", help="Chromium executable to use instead of Playwright's")
    args = parser.parse_args()
    with served(args.target) as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.chrome)
        check_studio(browser, url)
        check_without_javascript(browser, url)
        browser.close()
    print("Receipt studio browser checks passed.")


if __name__ == "__main__":
    main()
