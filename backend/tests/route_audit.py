"""Opt-in pytest plugin that records route templates, response codes and the tests that exercised them."""

import json
import os
from collections import defaultdict
from pathlib import Path

import pytest
from fastapi import FastAPI
from starlette.routing import compile_path


def pytest_addoption(parser):
    parser.addoption("--route-report", type=Path, help="write the HTTP and WebSocket test inventory to this JSON file")


def pytest_configure(config):
    target = config.getoption("--route-report")
    if target is None:
        return

    original = FastAPI.__call__
    routes = {}
    responses = defaultdict(set)

    async def observed(app, scope, receive, send):
        if scope["type"] not in {"http", "websocket"}:
            return await original(app, scope, receive, send)
        if not routes:
            for path, operations in app.openapi()["paths"].items():
                for method in operations:
                    routes[method.upper(), path] = compile_path(path)[0]

        method = scope.get("method", "WS")

        async def record(message):
            if message["type"] in {"http.response.start", "websocket.accept", "websocket.close"}:
                path = getattr(scope.get("route"), "path", None)
                if path is None:
                    # An origin or rate-limit check can reply before the router sets scope["route"].
                    path = next((p for (m, p), pattern in routes.items()
                                 if m == method and pattern.fullmatch(scope["path"])), None)
                if path is not None:
                    code = message.get("status", message.get("code", 101))
                    test = os.environ.get("PYTEST_CURRENT_TEST", "").split(" (")[0].split("[")[0]
                    responses[method, path, code].add(test)
            await send(message)

        return await original(app, scope, receive, record)

    patch = pytest.MonkeyPatch()
    patch.setattr(FastAPI, "__call__", observed)
    config.add_cleanup(patch.undo)

    def write_report():
        report = {"http_operations": sorted(routes),
                  "responses": [[*entry, sorted(tests)] for entry, tests in sorted(responses.items())]}
        target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    config.add_cleanup(write_report)
