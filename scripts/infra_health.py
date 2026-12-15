"""Read-only production probes. Run with Python 3.10+ and curl 8.4+."""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Target:
    name: str
    url: str
    media: str
    size: int
    attempt_seconds: int
    budget_seconds: int


BACKEND = Target("Render and Supabase", "https://har-gram-hisab-api.onrender.com/api/ready",
                 "application/json", 4096, 70, 175)
FRONTEND = Target("Vercel welcome", "https://har-gram-hisab.vercel.app/welcome",
                  "text/html", 512 * 1024, 15, 55)
RETRY_HTTP = {408, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class Response:
    status: int
    media: str
    body: bytes
    retry_after: str = ""


class ProbeFailure(Exception):
    def __init__(self, reason: str, *, transient: bool = False, retry_after: str = ""):
        super().__init__(reason)
        self.transient = transient
        self.retry_after = retry_after


@dataclass(frozen=True)
class Result:
    target: Target
    ok: bool
    attempts: int
    elapsed: float
    last_attempt: float
    detail: str


def fetch(target: Target, seconds: float) -> Response:
    """One bounded HTTPS request. Keep provider bodies and headers out of logs."""
    with TemporaryDirectory() as directory:
        body = Path(directory) / "response"
        command = [
            "curl", "--disable", "--silent", "--proto", "=https", "--tlsv1.2",
            "--connect-timeout", f"{min(10, seconds):.3f}", "--max-time", f"{seconds:.3f}",
            "--max-filesize", str(target.size), "--output", str(body),
            "--header", f"Accept: {target.media}", "--header", "Cache-Control: no-cache",
            "--write-out", "%{http_code}\n%{content_type}\n%header{retry-after}\n",
            target.url,
        ]
        try:
            completed = subprocess.run(command, capture_output=True, timeout=seconds, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ProbeFailure("request timed out", transient=True) from exc
        fields = completed.stdout.decode("utf-8", errors="replace").split("\n", 3)
        errors = {
            5: ("proxy DNS resolution failed", True),
            6: ("DNS resolution failed", True),
            7: ("could not connect", True),
            18: ("response was interrupted", True),
            28: ("request timed out", True),
            35: ("TLS handshake failed", True),
            52: ("empty network response", True),
            55: ("network send failed", True),
            56: ("network receive failed", True),
            60: ("TLS certificate validation failed", False),
            63: ("response exceeded size limit", target == BACKEND and (
                (len(fields) > 1 and fields[1].startswith("text/html")) or fields[0] in {"502", "503", "504"})),
        }
        if completed.returncode:
            reason, transient = errors.get(completed.returncode, (f"curl exit {completed.returncode}", False))
            raise ProbeFailure(reason, transient=transient)
        try:
            status = int(fields[0])
            media = fields[1].split(";", 1)[0].strip().lower()
            after = fields[2].strip()
        except (ValueError, IndexError) as exc:
            raise ProbeFailure("could not read HTTP response metadata") from exc
        with body.open("rb") as response:
            raw = response.read(target.size + 1)
        return Response(status, media, raw, after)


def validate(target: Target, response: Response) -> None:
    if len(response.body) > target.size:
        raise ProbeFailure("response exceeded size limit")
    if response.status != 200:
        detail = f"HTTP {response.status}"
        if 300 <= response.status < 400:
            detail += " redirect refused"
        elif target == BACKEND and response.status == 503 and response.media == "application/json":
            try:
                data = json.loads(response.body)
                if isinstance(data, dict) and data.get("ok") is False:
                    detail += " database readiness check failed"
            except (ValueError, UnicodeError, RecursionError):
                pass
        raise ProbeFailure(detail, transient=response.status in RETRY_HTTP, retry_after=response.retry_after)
    if response.media != target.media:
        reason = "expected JSON, received HTML (possibly starting)" if target == BACKEND and response.media == "text/html" else "unexpected content type"
        raise ProbeFailure(reason, transient=target == BACKEND and response.media == "text/html")
    if target == FRONTEND:
        if b"Digitizing Gold, Preserving Trust" not in response.body:
            raise ProbeFailure("welcome page identifier missing")
        return
    try:
        data = json.loads(response.body)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ProbeFailure("invalid JSON") from exc
    if not isinstance(data, dict) or data.get("ok") is not True:
        raise ProbeFailure("JSON readiness was not true", transient=True)


def retry_seconds(value: str) -> float:
    if value.isascii() and value.isdigit() and len(value) < 10:
        return float(value)
    if value.isascii() and value.isdigit():
        return float("inf")
    if not value:
        return 0
    try:
        when = parsedate_to_datetime(value)
        return max(0, (when - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 0


def run_probe(target: Target, *, request=fetch, clock=time.monotonic, sleep=time.sleep, jitter=random.uniform, log=print) -> Result:
    start = clock()
    deadline = start + target.budget_seconds
    for attempt in range(1, 4):
        began = clock()
        try:
            validate(target, request(target, min(target.attempt_seconds, deadline - began)))
        except ProbeFailure as exc:
            latency = clock() - began
            reason = str(exc)
            log(f"{target.name} attempt {attempt}: {reason} ({latency:.2f}s)", flush=True)
            if exc.transient and attempt < 3:
                wait = max(5 * 2 ** (attempt - 1) + jitter(0, 2), retry_seconds(exc.retry_after))
                if clock() + wait + 1 < deadline:
                    sleep(wait)
                    continue
                reason += "; retry would exceed probe budget"
            return Result(target, False, attempt, clock() - start, latency, reason)
        latency = clock() - began
        log(f"{target.name} attempt {attempt}: healthy ({latency:.2f}s)", flush=True)
        return Result(target, True, attempt, clock() - start, latency, "Healthy" if attempt == 1 else "Recovered on retry")
    raise AssertionError("all probe outcomes must return a result")


def history_message(previous: str, healthy: bool) -> str:
    if previous == "failure":
        return "Recovered since the previous production run." if healthy else "Unhealthy across consecutive production runs."
    if not healthy:
        return "One or more production checks failed. See the runbook."
    return "Both production checks passed."


def main() -> int:
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run_probe, (BACKEND, FRONTEND)))
    healthy = all(row.ok for row in results)
    previous = os.environ.get("PROBE_PREVIOUS", "unknown")
    summary = ["## Infrastructure health", "", history_message(previous, healthy), "",
               "| Target | Status | Attempts | Last request | Total |", "| --- | --- | --- | --- | --- |"]
    for row in results:
        summary.append(f"| {row.target.name} | {row.detail} | {row.attempts} | {row.last_attempt:.2f}s | {row.elapsed:.2f}s |")
    if previous == "unknown":
        summary.extend(["", "No previous production conclusion was available."])
    summary.extend(["", "[Recovery runbook](https://github.com/rohanambati-bot/gavs/blob/main/docs/INFRASTRUCTURE_MONITORING.md)", ""])
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as file:
            file.write("\n".join(summary))
    if not healthy:
        print("::error::Production check failed. See the run summary and recovery runbook.")
    elif previous == "failure":
        print("::notice::Infrastructure recovered since the previous production run.")
    return 0 if healthy else 1


if __name__ == "__main__":
    sys.exit(main())
