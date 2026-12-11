"""Time a real WhatsApp self-chat reply against a disposable OpenWA pilot job."""

import argparse
import hmac
import json
import re
import secrets
from contextlib import suppress
from datetime import datetime
from functools import partial
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Thread
from time import perf_counter, time
from urllib.parse import urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
from dotenv import dotenv_values

PILOT_DIR = Path(__file__).resolve().parents[1] / "data" / "openwa-pilot"
PILOT_URL = "http://127.0.0.1:3101"
CALLBACK_PATH = "/openwa-self-reply-test"
CALLBACK_PORT = 8104


class PilotError(Exception):
    pass


def self_reply(payload, *, session_id, chat_ids, code):
    if not isinstance(payload, dict) or payload.get("sessionId") != session_id:
        return False
    data = payload.get("data")
    return (
        payload.get("event") == "message.sent"
        and isinstance(data, dict)
        and data.get("fromMe") is True
        and not data.get("isGroup")
        and data.get("type") == "text"
        and data.get("chatId") in chat_ids
        and data.get("body") == code
    )


class ReplyHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, secret, matches, replies, **kwargs):
        self.secret = secret
        self.matches = matches
        self.replies = replies
        super().__init__(*args, **kwargs)

    def log_message(self, *_args):
        pass

    def do_POST(self):
        arrived = perf_counter()
        if self.path != CALLBACK_PATH:
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400)
            return
        if not 0 < size <= 65_536:
            self.send_error(413)
            return
        self.connection.settimeout(5)
        raw = self.rfile.read(size)
        signature = b"sha256=" + hmac.new(self.secret, raw, sha256).hexdigest().encode()
        if not hmac.compare_digest(self.headers.get("X-OpenWA-Signature", "").encode(), signature):
            self.send_error(401)
            return
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeError):
            self.send_error(400)
            return
        if self.matches(payload):
            with suppress(Full):
                self.replies.put_nowait((payload, arrived))
        self.send_response(200)
        self.end_headers()


def pilot_worker(owner, phone):
    rows = owner.get("/api/karigars").raise_for_status().json()
    existing = next((row for row in rows if row.get("phone") == phone), None)
    if existing:
        if existing["name"] != "WhatsApp Delivery Test":
            raise PilotError("The linked number already belongs to a different worker in the pilot shop.")
        return existing
    return owner.post("/api/karigars", json={
        "name": "WhatsApp Delivery Test", "phone": phone, "language": "en", "data_consent": True,
    }).raise_for_status().json()


def confirm_test_job(owner, job):
    # Use the ordinary receipt confirmation action on the one job created by this run.
    path = urlsplit(job["parchi_url"]).path
    if not re.fullmatch(r"/p/[A-Za-z0-9_-]+", path):
        raise PilotError("The test job has an unexpected receipt link.")
    result = owner.post(f"/api{path}/confirm", json={"version_seq": job["state"]["version_seq"]})
    if result.raise_for_status().json()["result"] != "confirmed":
        raise PilotError("The test job did not accept this confirmation.")
    details = owner.get(f"/api/jobs/{job['id']}").raise_for_status().json()
    if details["status"] != "confirmed":
        raise PilotError("The owner API did not show Confirmed.")
    return details


def run_test(gateway, owner, session_id, *, timeout, check):
    session = gateway.get("").raise_for_status().json()
    if session["status"] != "ready":
        raise PilotError(f"OpenWA is {session['status']}. Open its Sessions page and wait for Ready.")
    digits = str(session.get("phone") or "").lstrip("+")
    if not re.fullmatch(r"[1-9][0-9]{6,14}", digits):
        raise PilotError("OpenWA did not report a valid linked number.")
    health = owner.get("/api/health").raise_for_status().json()
    if health.get("demo") is not False or health.get("whatsapp") != "openwa":
        raise PilotError("Port 3101 must run the separate OpenWA pilot.")
    owner.post("/api/auth/login", json={
        "shop_id": "openwa_pilot", "passcode": (PILOT_DIR / "shop-password").read_text(),
    }).raise_for_status()

    code = "CONFIRM TEST " + secrets.token_hex(5).upper()
    secret = secrets.token_hex(32)
    chat_ids = {f"{digits}@c.us", f"{digits}@s.whatsapp.net"}
    lid = gateway.get(f"/contacts/{digits}/lid")
    if lid.is_success and (alias := lid.json().get("lid")) and re.fullmatch(r"[0-9]+@lid", alias):
        chat_ids.add(alias)
    replies = Queue(maxsize=1)
    handler = partial(ReplyHandler, secret=secret.encode(), replies=replies,
                      matches=partial(self_reply, session_id=session_id, chat_ids=chat_ids, code=code))
    url = f"http://host.docker.internal:{CALLBACK_PORT}{CALLBACK_PATH}"
    with ThreadingHTTPServer(("127.0.0.1", CALLBACK_PORT), handler) as listener:
        thread = Thread(target=listener.serve_forever, daemon=True)
        thread.start()
        hook_id = None
        try:
            # Binding the local port first ensures a previous live run cannot lose its subscription.
            for hook in gateway.get("/webhooks").raise_for_status().json():
                if hook.get("url") == url:
                    gateway.delete(f"/webhooks/{hook['id']}").raise_for_status()
            hook_id = gateway.post("/webhooks", json={
                "url": url, "events": ["message.sent"], "secret": secret, "retryCount": 0,
                "filters": {"conditions": [
                    {"field": "chatId", "operator": "is", "value": sorted(chat_ids)},
                    {"field": "body", "operator": "equals", "value": code, "caseSensitive": True},
                    {"field": "fromMe", "operator": "is", "value": True},
                ]},
            }).raise_for_status().json()["id"]
            checked = gateway.post(f"/webhooks/{hook_id}/test").raise_for_status().json()
            if not checked.get("success"):
                raise PilotError("OpenWA could not reach the signed local test receiver.")
            if check:
                print("Ready. OpenWA, pilot login and signed webhook are working. No WhatsApp message was sent.")
                return

            worker = pilot_worker(owner, "+" + digits)
            job = owner.post("/api/jobs", headers={"Idempotency-Key": secrets.token_hex(16)}, json={
                "karigar_id": worker["id"], "item": "chain", "karat": 22, "weight_g": "1", "wastage_pct": "5",
                "due_date": datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat(),
            }).raise_for_status().json()
            print(f"Test job: {PILOT_URL}/jobs/{job['id']}", flush=True)
            print(f"Send this exact text from your phone in WhatsApp → Message yourself:\n\n{code}\n", flush=True)
            print(f"Waiting up to {timeout} seconds. Press Ctrl+C to cancel.", flush=True)
            try:
                payload, arrived = replies.get(timeout=timeout)
            except Empty as exc:
                raise PilotError("No matching phone reply arrived. Run the command again to get a fresh code.") from exc

            details = confirm_test_job(owner, job)
            confirmed_at = time()
            print(f"Confirmed: {PILOT_URL}/jobs/{details['id']}")
            print(f"Webhook arrival to owner API confirmed: {(perf_counter() - arrived) * 1000:.0f} ms")
            if isinstance(ts := payload["data"].get("timestamp"), (int, float)) and ts > 0:
                print(f"WhatsApp recorded send to confirmed: {confirmed_at - ts:.2f} s (whole-second send timestamp)")
        finally:
            try:
                if hook_id:
                    gateway.delete(f"/webhooks/{hook_id}").raise_for_status()
                    print("Temporary OpenWA subscription removed.")
            finally:
                listener.shutdown()
                thread.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the pilot without creating a job or sending")
    parser.add_argument("--timeout", type=int, default=180, help="seconds to wait for the phone reply (default 180)")
    args = parser.parse_args()
    if not 1 <= args.timeout <= 900:
        parser.error("--timeout must be between 1 and 900 seconds")
    try:
        config = dotenv_values(PILOT_DIR / ".env")
        session_id = str(UUID(config.get("OPENWA_SESSION_ID") or "")) if config.get("OPENWA_SESSION_ID") else None
        if not session_id or not config.get("OPENWA_API_KEY"):
            raise PilotError("The existing pilot's private .env needs OPENWA_SESSION_ID and OPENWA_API_KEY.")
        with (
            httpx.Client(base_url=f"http://127.0.0.1:2785/api/sessions/{session_id}", timeout=8,
                         headers={"X-API-Key": config["OPENWA_API_KEY"]}, trust_env=False) as gateway,
            httpx.Client(base_url=PILOT_URL, timeout=8, trust_env=False) as owner,
        ):
            run_test(gateway, owner, session_id, timeout=args.timeout, check=args.check)
    except KeyboardInterrupt:
        parser.exit(130, "Test cancelled.\n")
    except httpx.HTTPStatusError as exc:
        parser.exit(1, f"A pilot service rejected the request (HTTP {exc.response.status_code}).\n")
    except (httpx.RequestError, OSError, PilotError, ValueError) as exc:
        message = str(exc) if isinstance(exc, PilotError) else "Check that the local pilot and OpenWA are running."
        parser.exit(1, message + "\n")


if __name__ == "__main__":
    main()
