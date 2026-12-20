import asyncio
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import statistics
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from telemetry import Match, Observation, Packet, analyze, replay

token = os.getenv("GSI_TOKEN", "")
if token and (len(token) < 24 or not token.isascii()):
    raise ValueError("Use a random ASCII token of at least 24 characters")
matches = {}
active = None if token else replay(900)
playing = False
server = FastMCP("Dota Coach", stateless_http=True, json_response=True)
readonly = ToolAnnotations(readOnlyHint=True)
Session = Annotated[str, Field(min_length=1, max_length=64)]


def resolve(key):
    if key is None:
        return active if active and not active.complete else None
    if active and key == active.id:
        return active
    return visible_matches().get(key)


def visible_matches():
    return {k: m for k, m in matches.items() if active and m.profile == active.profile}


@server.tool(annotations=readonly)
async def analyze_match(
    session_id: Session | None = None,
    window_seconds: Annotated[int, Field(ge=180, le=3600)] = 300,
) -> dict[str, Any]:
    """Compare 180s last-hit rates within the requested game seconds. Cite exact intervals,
    leave causes unknown and suggest one practice goal in the player's language."""
    m = resolve(session_id)
    if session_id and not m:
        return {"status": "unknown_session"}
    data = analyze(m, matches.values(), window_seconds)
    data.pop("chart", None)
    row = data.get("current")
    data["summary"] = data["status"] + (
        f" · {row['start']}–{row['end']} s: {row['rate']} LH/min" if row else ""
    )
    return data


@server.tool(annotations=readonly)
async def list_matches(
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
) -> dict[str, Any]:
    """List recent recorded sessions and their last game clock in seconds."""
    recent = list(visible_matches().values()) if token else [active]
    return {"matches": [m.info() for m in reversed(recent[-limit:])]}


@server.tool(annotations=readonly)
async def get_metric_series(
    session_id: Session,
    metric: Literal["lh_per_min", "last_hits"],
    start_s: int,
    end_s: int,
) -> dict[str, Any]:
    """Get observed samples in an inclusive range of up to 600 game seconds."""
    if not -3600 <= start_s < end_s <= 86400 or end_s - start_s > 600:
        raise ValueError("Invalid interval")
    m = resolve(session_id)
    if not m:
        return {"status": "unknown_session"}
    rates = m.series()
    return dict(
        **m.info(),
        metric=metric,
        points=[
            [p.t, p.hits if metric == "last_hits" else rates.get(p.t, {}).get("rate")]
            for p in m.points
            if start_s <= p.t <= end_s
        ],
    )


@server.tool(annotations=readonly)
async def get_item_timings(session_id: Session) -> dict[str, Any]:
    """First observed possession in game seconds. Compare with same-hero possession medians. Purchase times unknown."""
    m = resolve(session_id)
    if not m:
        return {"status": "unknown_session"}
    benchmark = {}
    for name in m.items:
        times = [
            other.items[name]
            for other in matches.values()
            if other.complete
            and other.id != m.id
            and other.hero == m.hero
            and other.source == m.source
            and other.profile == m.profile
            and name in other.items
        ]
        benchmark[name] = {
            "n": len(times),
            "median": statistics.median(times) if len(times) >= 3 else None,
        }
    return dict(**m.info(), first_seen=m.items, purchases=None, benchmark=benchmark)


async def tick():
    global active, playing
    while True:
        await asyncio.sleep(1)
        if playing:
            active = replay(active.points[-1].t + 10)
            playing = active.points[-1].t < 1080


@asynccontextmanager
async def lifespan(app):
    app.state.latest = 0
    if token:
        app.state.db = db = sqlite3.connect(os.getenv("COACH_DB", "coach.db"))
        db.execute(
            "CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, data TEXT)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS observations(session TEXT, t INTEGER, hits INTEGER, received REAL, version INTEGER, PRIMARY KEY(session,t))"
        )
        # Alpha 1 stored unowned JSON sessions. Keep them intact but never
        # attribute them to whichever Steam account connects first.
        for key, blob in db.execute(
            "SELECT * FROM sessions WHERE json_extract(data, '$.profile') IS NOT NULL ORDER BY rowid DESC LIMIT 100"
        ).fetchall()[::-1]:
            data = json.loads(blob)
            data["points"] = [
                Observation(*row)
                for row in db.execute(
                    "SELECT t,hits,received,version FROM observations WHERE session=? ORDER BY t",
                    (key,),
                )
            ]
            matches[key] = Match(**data)
    task = asyncio.create_task(tick())
    try:
        async with server.session_manager.run():
            yield
    finally:
        task.cancel()
        if token:
            db.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


def allowed(request):
    origin = request.headers.get("origin")
    return not origin or origin == "http://" + request.headers["host"]


@app.middleware("http")
async def guard(request, call_next):
    if not allowed(request):
        from fastapi.responses import Response

        return Response(status_code=403)
    return await call_next(request)


@app.post("/gsi", status_code=204)
async def ingest(request: Request):
    global active
    if not token:
        raise HTTPException(404)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 65536:
            raise HTTPException(413)
        body.extend(chunk)
    try:
        raw = json.loads(body)
        secret = raw["auth"]["token"]
        if not isinstance(secret, str) or not secrets.compare_digest(
            secret.encode(), token.encode()
        ):
            raise HTTPException(401)
    except (ValueError, TypeError, KeyError, RecursionError):
        raise HTTPException(401)
    try:
        packet = Packet.model_validate(raw)
        mid = str(packet.map.matchid)
        account = raw["player"].get("steamid")
        if (
            type(account) not in (int, str)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", str(account))
            or str(account) == "0"
        ):
            raise ValueError
        if (
            not re.fullmatch("[1-9][0-9]{0,19}", mid)
            or not raw["player"].get("steamid")
            or any(k.startswith("team") and k[4:].isdigit() for k in raw["player"])
        ):
            raise ValueError
        items = [
            v["name"]
            for k, v in raw.get("items", {}).items()
            if re.fullmatch("slot[0-8]", k)
            and isinstance(v, dict)
            and re.fullmatch("item_[a-z0-9_]{1,64}", str(v.get("name")))
        ]
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(422)
    profile = hmac.digest(
        token.encode(), ("profile:" + str(account)).encode(), "sha256"
    ).hex()
    key = hashlib.sha256((token + ":v2:" + mid).encode()).hexdigest()[:20]
    db = request.app.state.db
    m = matches.get(key)
    final = packet.map.game_state == "DOTA_GAMERULES_STATE_POST_GAME"
    background = (
        active is not None
        and active.id != key
        and (m is not None or final or int(mid) < request.app.state.latest)
    )
    if background and (not final or m is None):
        return
    if m is None:
        if db.execute("SELECT 1 FROM sessions WHERE id=?", (key,)).fetchone():
            return
        m = Match(key, packet.hero.name[14:], "live", profile=profile)
    if m.profile != profile or m.hero != packet.hero.name[14:]:
        raise HTTPException(409)
    # Stage only the tail. The published session stays untouched until commit.
    staged = replace(m, points=m.points[-1:], items=m.items.copy())
    if not staged.ingest(packet, items):
        return
    point = staged.points[-1]
    data = {
        "id": key,
        "profile": profile,
        "source": "live",
        "hero": m.hero,
        "items": staged.items,
        "complete": staged.complete,
    }
    try:
        with db:
            db.execute(
                "INSERT OR REPLACE INTO sessions VALUES (?,?)", (key, json.dumps(data))
            )
            db.execute(
                "INSERT OR REPLACE INTO observations VALUES (?,?,?,?,?)",
                (key, point.t, point.hits, point.received, point.version),
            )
    except sqlite3.Error as exc:
        raise HTTPException(503, "Could not save telemetry") from exc
    if m.points and m.points[-1].t == point.t:
        m.points.pop()
    m.points.append(point)
    staged.points = m.points
    matches.pop(key, None)
    matches[key] = staged
    if not background:
        active = staged
        request.app.state.latest = int(mid)
    if len(matches) > 100:
        matches.pop(next(k for k in matches if k != active.id))


@app.websocket("/ws")
async def socket(ws: WebSocket):
    global active, playing
    if not allowed(ws):
        await ws.close()
        return
    await ws.accept()
    try:
        while True:
            await ws.send_json(
                dict(**analyze(active, matches.values()), playing=playing)
            )
            try:
                cmd = await asyncio.wait_for(ws.receive_text(), 1)
            except TimeoutError:
                continue
            if token:
                continue
            if cmd == "toggle":
                if active.points[-1].t == 1080:
                    active = replay(540)
                playing = not playing
            elif (
                cmd.isascii()
                and cmd.isdigit()
                and len(cmd) <= 4
                and 0 <= int(cmd) <= 1080
            ):
                playing = False
                active = replay(int(cmd) // 10 * 10)
    except WebSocketDisconnect:
        pass


app.router.routes.extend(server.streamable_http_app().routes)
app.mount("/", StaticFiles(directory="ui/dist", html=True, check_dir=False))
