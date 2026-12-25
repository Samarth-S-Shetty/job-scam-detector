"""HTTP API and static frontend."""

import json
import logging
from collections.abc import Iterator
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import pipeline, ratelimit
from .errors import RateLimitedError, ScamCheckError
from .models import AnalyzeRequest, Report

log = logging.getLogger(__name__)
STATIC = Path(__file__).resolve().parent.parent / "static"

api = FastAPI(title="ScamCheck")
api.mount("/static", StaticFiles(directory=STATIC), name="static")


@api.exception_handler(ScamCheckError)
def handle_error(_: Request, exc: ScamCheckError) -> JSONResponse:
    headers = {"Retry-After": str(exc.retry_after)} if isinstance(exc, RateLimitedError) else None
    return JSONResponse({"detail": str(exc)}, status_code=exc.status_code, headers=headers)


@api.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@api.get("/health")
def health() -> dict:
    return {"status": "ok"}


@api.post("/analyze")
def analyze(body: AnalyzeRequest, request: Request) -> Report:
    """Run a check and return the full report."""
    ratelimit.limit(request)
    return pipeline.run(body.company, body.email_content)


@api.post("/analyze/stream")
def analyze_stream(body: AnalyzeRequest, request: Request) -> StreamingResponse:
    """Run a check, sending one JSON line per finished step, then the report or an error."""
    ratelimit.limit(request)

    def events() -> Iterator[str]:
        try:
            for step, update in pipeline.stream(body.company, body.email_content):
                yield _line({"type": "step", "step": step})
                if "report" in update:
                    yield _line({"type": "report", "report": update["report"].model_dump()})
        except ScamCheckError as exc:
            yield _line({"type": "error", "detail": str(exc)})
        except Exception:
            log.exception("Check failed")
            yield _line({"type": "error", "detail": "Something broke on the server."})

    return StreamingResponse(
        events(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )


def _line(event: dict) -> str:
    return json.dumps(event) + "\n"
