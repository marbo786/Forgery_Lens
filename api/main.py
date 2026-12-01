import asyncio
import ipaddress
import json
import logging
import os
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from math import ceil
from pathlib import Path
from time import monotonic, perf_counter
from uuid import uuid4

import anyio
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.requests import ClientDisconnect

from . import __version__
from .contracts import Analysis, Prediction
from .imaging import FORMATS, MAX_BYTES, MAX_PIXELS, ImageRejected, decode_image
from .signal import create_predictor

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "release"
EXPERIMENTS = ("summary", "robustness", "ablations", "calibration")
RATE_LIMIT = 30
RATE_WINDOW_SECONDS = 60
MAX_RATE_CLIENTS = 2048
MAX_QUEUED_REQUESTS = 2
QUEUE_WAIT_SECONDS = 5
UPLOAD_TIMEOUT_SECONDS = 20
STUDIO_URL = "https://patient-cake-9531.marboo786.workers.dev/"
DEFAULT_ADAPTER = "api.signal:create_predictor"
ADAPTER_FACTORIES = {DEFAULT_ADAPTER: create_predictor}
log = logging.getLogger("forgerylens.api")
access_log = logging.getLogger("forgerylens.access")
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-site",
}
# JSON responses never need to load anything. The interactive /docs pages load Swagger UI from a CDN,
# so they keep FastAPI's defaults; the local reference studio sets its own policy.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
DOCS_PATHS = ("/docs", "/docs/oauth2-redirect", "/redoc")


def configure_logging():
    """Emit forgerylens.* records at FORGERYLENS_LOG_LEVEL, one line each.

    Records still propagate, so a host that configures the root logger (or pytest) receives them. A handler is
    only attached when nothing above would print them; uvicorn configures its own loggers, not the root.
    """
    service = logging.getLogger("forgerylens")
    service.setLevel(os.getenv("FORGERYLENS_LOG_LEVEL", "INFO").upper())
    if service.handlers or logging.getLogger().handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    service.addHandler(handler)


class ServiceHeaders:
    """Add security headers and an X-Request-ID, and log one line per request.

    The log records method, path, status, latency and request id only: no client address, query
    string, headers or body, so uploaded documents never reach the logs.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid4().hex
        started = perf_counter()
        status = 500

        async def send_with_headers(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
                if scope["path"] not in DOCS_PATHS:
                    headers.setdefault("Content-Security-Policy", API_CSP)
                headers["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            access_log.info(json.dumps({
                "request_id": request_id, "method": scope["method"], "path": scope["path"],
                "status": status, "ms": round((perf_counter() - started) * 1000, 2),
            }))


def proxy_hops():
    """How many trusted reverse proxies append to X-Forwarded-For in front of this service."""
    value = os.getenv("FORGERYLENS_TRUSTED_PROXY_HOPS", "0").strip() or "0"
    if not value.isdecimal() or int(value) > 8:
        log.error("Ignoring invalid FORGERYLENS_TRUSTED_PROXY_HOPS; rate limits use the direct peer")
        return 0
    return int(value)


TRUSTED_PROXY_HOPS = proxy_hops()


def client_address(request: Request) -> str:
    """The rate-limit key: the direct peer, or the address the trusted proxies recorded for it.

    Each trusted proxy appends the address it received the request from, so with N trusted hops the
    N-th entry from the right is the client. Entries further left are supplied by the client and are
    never trusted.
    """
    peer = request.client.host if request.client else ""
    if not TRUSTED_PROXY_HOPS:
        return peer
    forwarded = [part.strip() for header in request.headers.getlist("x-forwarded-for")
                 for part in header.split(",") if part.strip()]
    if len(forwarded) < TRUSTED_PROXY_HOPS:
        return peer
    candidate = forwarded[-TRUSTED_PROXY_HOPS]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return peer


class AnalysisAdmission:
    def __init__(self):
        self.clients: OrderedDict[str, deque[float]] = OrderedDict()
        self.worker = asyncio.Lock()
        self.pending = 0

    def check_rate(self, client: str):
        now = monotonic()
        cutoff = now - RATE_WINDOW_SECONDS
        while self.clients and next(iter(self.clients.values()))[-1] <= cutoff:
            self.clients.popitem(last=False)
        recent = self.clients.get(client)
        if recent is None:
            if len(self.clients) >= MAX_RATE_CLIENTS:
                oldest = next(iter(self.clients.values()))[-1]
                raise HTTPException(503, "Analysis is temporarily at capacity.",
                                    headers={"Retry-After": str(max(1, ceil(oldest + RATE_WINDOW_SECONDS - now)))})
            recent = self.clients[client] = deque()
        while recent and recent[0] <= cutoff:
            recent.popleft()
        if len(recent) >= RATE_LIMIT:
            raise HTTPException(429, "This client has reached its analysis limit.",
                                headers={"Retry-After": str(max(1, ceil(recent[0] + RATE_WINDOW_SECONDS - now))),
                                         "Cache-Control": "no-store"})
        recent.append(now)
        self.clients.move_to_end(client)

    @asynccontextmanager
    async def slot(self):
        retry = {"Retry-After": str(max(1, ceil(QUEUE_WAIT_SECONDS)))}
        if self.pending >= 1 + MAX_QUEUED_REQUESTS:
            raise HTTPException(503, "The analysis queue is full. Try again shortly.", headers=retry)
        self.pending += 1
        try:
            try:
                with anyio.fail_after(QUEUE_WAIT_SECONDS):
                    await self.worker.acquire()
            except TimeoutError:
                raise HTTPException(503, "The analysis queue wait expired. Try again shortly.", headers=retry) from None
            try:
                yield
            finally:
                self.worker.release()
        finally:
            self.pending -= 1


def load_predictor():
    adapter = os.getenv("FORGERYLENS_ADAPTER")
    if adapter is None:
        adapter = DEFAULT_ADAPTER if (RELEASE / "model.npz").is_file() else ""
    if not adapter:
        return None
    factory = ADAPTER_FACTORIES.get(adapter)
    if factory is None:
        log.error("Unsupported FORGERYLENS_ADAPTER setting")
        return None
    try:
        predictor = factory()
        if not isinstance(predictor.version, str) or not predictor.version.strip():
            raise ValueError("missing model version")
        if not callable(predictor.predict):
            raise ValueError("missing predictor method")
    except Exception:
        log.exception("Model adapter failed to load")
        return None
    return predictor


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    app.state.predictor = load_predictor()
    app.state.analysis_admission = AnalysisAdmission()
    yield


app = FastAPI(title="ForgeryLens", version=__version__, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[item.strip() for item in os.getenv("FORGERYLENS_ORIGINS", "").split(",") if item.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    expose_headers=["Retry-After", "X-Request-ID"],
)
app.add_middleware(ServiceHeaders)


def decode_document(content: bytes):
    try:
        return decode_image(content)
    except ImageRejected as error:
        raise HTTPException(error.status, str(error)) from error


@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "model_ready": app.state.predictor is not None}


@app.get("/api/v1/ready", include_in_schema=False)
async def readiness():
    if app.state.predictor is None:
        raise HTTPException(503, "The configured release model is unavailable.")
    return {"status": "ready"}


@app.get("/api/v1/model-info")
async def model_info():
    predictor = app.state.predictor
    return {
        "available": predictor is not None,
        "version": predictor.version if predictor else None,
        "scope": getattr(predictor, "meta", {}).get("scope") if predictor else None,
        "max_bytes": MAX_BYTES,
        "max_pixels": MAX_PIXELS,
        "formats": list(FORMATS),
    }


def analyze_document(predictor, content: bytes) -> Analysis:
    image = decode_document(content)
    started = perf_counter()
    try:
        prediction = Prediction.model_validate(predictor.predict(image))
    except Exception as error:
        log.error("Model prediction failed (%s)", type(error).__name__)
        raise HTTPException(500, "Model analysis failed.") from error

    return Analysis(
        **prediction.model_dump(),
        analysis_id=str(uuid4()),
        model_version=predictor.version,
        inference_ms=round((perf_counter() - started) * 1000, 2),
        image_width=image.width,
        image_height=image.height,
        rejected=prediction.decision == "inconclusive",
    )


@app.post("/api/v1/analyze", response_model=Analysis)
async def analyze(request: Request):
    predictor = request.app.state.predictor
    if predictor is None:
        raise HTTPException(503, "Analysis is unavailable until a trained model is installed.")
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() not in (
        "image/jpeg", "image/png", "image/webp", "application/octet-stream"
    ):
        raise HTTPException(415, "Send the encoded image as the request body.")
    admission = request.app.state.analysis_admission
    admission.check_rate(client_address(request))
    async with admission.slot():
        content = bytearray()
        try:
            with anyio.fail_after(UPLOAD_TIMEOUT_SECONDS):
                async for chunk in request.stream():
                    if len(content) + len(chunk) > MAX_BYTES:
                        raise HTTPException(413, "Choose an image no larger than 8 MiB.")
                    content.extend(chunk)
        except (TimeoutError, ClientDisconnect):
            raise HTTPException(408, "The image upload timed out or was interrupted.") from None
        if not content:
            raise HTTPException(400, "Choose a nonempty image.")
        return await run_in_threadpool(analyze_document, predictor, bytes(content))


@app.get("/api/v1/experiments/{section}")
def experiments(section: str):
    if section not in EXPERIMENTS:
        raise HTTPException(404, "Unknown experiment section.")
    folder = os.getenv("FORGERYLENS_EXPERIMENTS_DIR", str(RELEASE))
    if folder:
        path = Path(folder) / (section + ".json")
        try:
            with path.open("rb") as artifact:
                envelope = json.loads(artifact.read(512 * 1024 + 1))
            if isinstance(envelope, dict) and isinstance(envelope.get("run_id"), str) and envelope["run_id"]:
                return {"status": "available", "artifact": envelope}
        except (OSError, ValueError):
            pass
    return {"status": "pending", "artifact": None}


@app.get("/", include_in_schema=False)
def index():
    """The public studio is a separate static site; this service only serves the API."""
    return {"service": "ForgeryLens API", "version": __version__, "docs": "/docs", "studio": STUDIO_URL}


REFERENCE_RESEARCH = os.getenv("FORGERYLENS_REFERENCE_RESEARCH") == "1"

if REFERENCE_RESEARCH:
    from .reference_research import install

    install(app)
