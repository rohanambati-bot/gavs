"""Live updates go straight to the API origin with a short-lived ticket (Vercel cut the proxied stream at ~135 s)."""

import asyncio
import time
from urllib.parse import parse_qs, urlsplit

from fastapi import Response

from app.api import channels
from app.core.security import sign


def test_ticket_opens_the_owner_stream_on_the_api_origin_only_for_a_short_while(owner, app_ctx, monkeypatch, shop_id):
    client = owner
    subscribed = []

    async def record(request, ctx, *topics):
        subscribed.append(topics)
        return Response(media_type="text/event-stream")

    monkeypatch.setattr(channels, "_sse", record)
    out = client.get("/api/stream/ticket").json()
    url = urlsplit(out["url"])
    assert out["url"].startswith(app_ctx.settings.public_api_url.rstrip("/") + "/api/stream/live?t=")
    ticket = parse_qs(url.query)["t"][0]
    assert client.get("/api/stream/live", params={"t": ticket}).status_code == 200
    assert subscribed[-1] == (f"shop:{shop_id}", f"owner:{shop_id}")

    assert client.get("/api/stream/live", params={"t": ticket[:-2] + "xx"}).status_code == 401  # tampered
    cookie_like = sign({"shop": shop_id, "iat": int(time.time())}, app_ctx.settings.secret_key)  # a session cookie is not a ticket
    assert client.get("/api/stream/live", params={"t": cookie_like}).status_code == 401
    monkeypatch.setattr(channels, "TICKET_S", -1)  # expired
    assert client.get("/api/stream/live", params={"t": ticket}).status_code == 401


def test_stream_sends_a_named_ping_the_page_can_watch(app_ctx, monkeypatch):
    monkeypatch.setattr(channels, "KEEPALIVE_S", 0.01)

    class Req:
        state = type("S", (), {})()

        async def is_disconnected(self):
            return False

    async def first_chunks():
        response = await channels._sse(Req(), app_ctx, "shop:x")
        chunks, it = [], response.body_iterator.__aiter__()
        for _ in range(3):
            chunks.append(await it.__anext__())
        await it.aclose()
        return chunks

    assert asyncio.run(first_chunks())[-1] == "event: ping\ndata: {}\n\n"
