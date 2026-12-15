"""Monitoring tests use synthetic responses and a fake clock."""

import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.infra_health import BACKEND, FRONTEND, ProbeFailure, Response, fetch, history_message, run_probe


READY = Response(200, "application/json", b'{"ok":true}')


class MonitorTests(unittest.TestCase):
    def run_sequence(self, *responses, target=BACKEND):
        now = 0.0
        calls = iter(responses)
        sleeps = []

        def clock():
            return now

        def wait(seconds):
            nonlocal now
            now += seconds
            sleeps.append(seconds)

        def request(_target, _budget):
            nonlocal now
            now += 0.1
            value = next(calls)
            if isinstance(value, Exception):
                raise value
            return value

        result = run_probe(target, request=request, clock=clock, sleep=wait, jitter=lambda *_: 1,
                           log=lambda *args, **kwargs: None)
        return result, sleeps

    def test_true_means_application_and_database_ready(self):
        result, waits = self.run_sequence(READY)
        self.assertTrue(result.ok)
        self.assertEqual(result.attempts, 1)
        self.assertEqual(waits, [])

    def test_frontend_marker(self):
        item = Response(200, "text/html", b"<h1>Digitizing Gold, Preserving Trust</h1>")
        self.assertTrue(self.run_sequence(item, target=FRONTEND)[0].ok)
        self.assertFalse(self.run_sequence(Response(200, "text/html", b"login"), target=FRONTEND)[0].ok)

    def test_database_503_is_reported(self):
        item = Response(503, "application/json", b'{"ok":false}')
        result, waits = self.run_sequence(item, item, item)
        self.assertFalse(result.ok)
        self.assertIn("database readiness check failed", result.detail)
        self.assertEqual(waits, [6, 11])

    def test_database_reconnection(self):
        failed = Response(503, "application/json", b'{"ok":false}')
        result, waits = self.run_sequence(failed, READY)
        self.assertTrue(result.ok)
        self.assertEqual(result.detail, "Recovered on retry")
        self.assertEqual(waits, [6])

    def test_render_cold_start(self):
        starting = Response(200, "text/html", b"<title>Starting</title>")
        result, waits = self.run_sequence(starting, READY)
        self.assertTrue(result.ok)
        self.assertEqual(waits, [6])
        self.assertFalse(self.run_sequence(starting, starting, starting)[0].ok)

    def test_transient_http_errors(self):
        for status in (408, 429, 500, 502, 503, 504):
            with self.subTest(status=status):
                self.assertTrue(self.run_sequence(Response(status, "text/html", b""), READY)[0].ok)

    def test_permanent_http_errors_fail_immediately(self):
        for status in (400, 401, 403, 404, 410):
            with self.subTest(status=status):
                result, waits = self.run_sequence(Response(status, "application/json", b"{}"))
                self.assertFalse(result.ok)
                self.assertEqual(waits, [])

    def test_wrong_content_type_fails_even_with_valid_json(self):
        result, waits = self.run_sequence(Response(200, "text/plain", READY.body))
        self.assertFalse(result.ok)
        self.assertEqual(waits, [])

    def test_invalid_json(self):
        result, _ = self.run_sequence(Response(200, "application/json", b'{"ok":'))
        self.assertEqual(result.detail, "invalid JSON")

    def test_false_readiness_is_strict(self):
        for body in (b'{"ok":false}', b'{"ok":"true"}', b'{"ok":1}', b'[]', b'{}'):
            with self.subTest(body=body):
                r = Response(200, "application/json", body)
                result, _ = self.run_sequence(r, r, r)
                self.assertFalse(result.ok)

    def test_rate_limit_respects_retry_after(self):
        result, waits = self.run_sequence(Response(429, "text/plain", b"", "18"), READY)
        self.assertTrue(result.ok)
        self.assertEqual(waits, [18])

    def test_long_retry_after_exceeds_budget(self):
        result, waits = self.run_sequence(Response(429, "text/plain", b"", "600"))
        self.assertFalse(result.ok)
        self.assertEqual(result.attempts, 1)
        self.assertEqual(waits, [])
        self.assertIn("exceed probe budget", result.detail)

    def test_retry_after_http_date(self):
        from datetime import datetime, timedelta, timezone
        from email.utils import format_datetime

        after = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=30), usegmt=True)
        result, waits = self.run_sequence(Response(429, "text/plain", b"", after), READY)
        self.assertTrue(result.ok)
        self.assertGreater(waits[0], 27)
        self.assertLessEqual(waits[0], 30)

    def test_timeout_exhaustion(self):
        timeout = ProbeFailure("request timed out", transient=True)
        result, waits = self.run_sequence(timeout, timeout, timeout)
        self.assertFalse(result.ok)
        self.assertEqual(waits, [6, 11])
        self.assertEqual(result.attempts, 3)

    def test_dns_recovers_and_bad_certificate_stays_failed(self):
        self.assertTrue(self.run_sequence(ProbeFailure("DNS resolution failed", transient=True), READY)[0].ok)
        result, waits = self.run_sequence(ProbeFailure("TLS certificate validation failed"))
        self.assertFalse(result.ok)
        self.assertEqual(waits, [])

    def test_redirect_is_refused(self):
        result, waits = self.run_sequence(Response(301, "text/html", b""))
        self.assertEqual(result.detail, "HTTP 301 redirect refused")
        self.assertEqual(waits, [])

    def test_oversized_even_if_json_starts_healthy(self):
        result, _ = self.run_sequence(Response(200, "application/json", READY.body + b" " * BACKEND.size))
        self.assertEqual(result.detail, "response exceeded size limit")

    def test_consecutive_failure_and_recovery_summaries(self):
        self.assertIn("consecutive", history_message("failure", False))
        self.assertIn("Recovered", history_message("failure", True))
        self.assertNotIn("Recovered", history_message("unknown", True))

    def test_curl_flags_and_metadata_parsing(self):
        def fake_run(command, **kwargs):
            self.assertIn("--disable", command)
            self.assertIn("=https", command)
            self.assertNotIn("--location", command)
            self.assertEqual(command[command.index("--max-filesize") + 1], str(BACKEND.size))
            self.assertEqual(kwargs["timeout"], 9)
            Path(command[command.index("--output") + 1]).write_bytes(READY.body)
            return subprocess.CompletedProcess(command, 0, b"200\nApplication/JSON; charset=utf-8\n15\n")
        with patch("scripts.infra_health.subprocess.run", side_effect=fake_run):
            self.assertEqual(fetch(BACKEND, 9), Response(200, "application/json", READY.body, "15"))

    def test_curl_timeout_is_transient(self):
        with patch("scripts.infra_health.subprocess.run", side_effect=subprocess.TimeoutExpired("curl", 2)):
            with self.assertRaises(ProbeFailure) as caught:
                fetch(BACKEND, 2)
            self.assertTrue(caught.exception.transient)


if __name__ == "__main__":
    unittest.main()
