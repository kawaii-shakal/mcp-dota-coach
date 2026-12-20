import asyncio
import socket
import sqlite3
import threading
import time

import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from websockets.asyncio.client import connect

import app
from telemetry import Match, Packet, analyze, replay


def packet(t, n):
    return {
        "map": {"clock_time": t, "matchid": "12345"},
        "player": {"steamid": "private", "last_hits": n, "gold": 999 - t},
        "hero": {"name": "npc_dota_hero_axe"},
    }


def test_windows():
    m = Match("a", "axe", "live")

    def add(t, n):
        return m.ingest(Packet.model_validate(packet(t, n)), now=1)

    for t in range(0, 181, 30):
        add(t, t // 10)
    add(180, 18)
    assert len(m.points) == 7 and m.series()[180]["rate"] == 6
    assert not add(100, 8)
    assert analyze(m, [], now=12)["status"] == "stale"
    assert analyze(m, [], now=10)["status"] == "insufficient_baseline"
    for t, n in [(210, None), (240, 24), (270, 0), (340, 3)]:
        add(t, n)
        assert t not in m.series()
    assert analyze(None, [])["status"] == "no_active_match"


def test_live(tmp_path, monkeypatch):
    key = "a" * 32
    monkeypatch.setattr(app, "token", key)
    monkeypatch.setattr(app, "server", app.FastMCP("test", stateless_http=True))
    app.server.streamable_http_app()
    monkeypatch.setattr(app, "active", None)
    monkeypatch.setattr(app, "matches", {})
    monkeypatch.setenv("COACH_DB", str(tmp_path / "test.db"))
    with TestClient(app.app, base_url="http://localhost:8000") as c:
        p = packet(0, 0)
        assert c.post("/gsi", json=p).status_code == 401
        assert c.post("/gsi", content=b"x" * 65537).status_code == 413
        p["auth"] = {"token": key}
        assert (
            c.post("/gsi", json=p, headers={"origin": "http://other"}).status_code
            == 403
        )
        assert c.post("/gsi", json=p).status_code == 204
        first = app.active.id
        p["map"]["matchid"] = 12346
        assert c.post("/gsi", json=p).status_code == 204
        assert app.active.id != first and len(app.matches) == 2
        blob = str(
            sqlite3.connect(tmp_path / "test.db")
            .execute("select * from sessions")
            .fetchall()
        )
        assert all(s not in blob for s in ["private", "steamid", key, "gold", "auth"])
        p["player"] = {"team2": {}}
        assert c.post("/gsi", json=p).status_code == 422


@pytest.fixture
def url(monkeypatch):
    monkeypatch.setattr(app, "token", "")
    monkeypatch.setattr(app, "active", replay(900))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app.app, log_level="error"))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.02)
            assert server.started
            yield f"127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(5)


def test_streamable(url):
    import json

    async def run():
        async with (
            connect("ws://" + url + "/ws") as ws,
            streamable_http_client("http://" + url + "/mcp") as (read, write, _),
            ClientSession(read, write) as client,
        ):
            await client.initialize()
            assert len((await client.list_tools()).tools) == 4
            for t, status in [(900, "below"), (1080, "recovered")]:
                if t == 1080:
                    await ws.send("1080")
                snap = json.loads(await ws.recv())
                while snap["clock"] != t:
                    snap = json.loads(await ws.recv())
                result = (await client.call_tool("analyze_match", {})).structuredContent
                assert result["current"] == snap["current"]
                assert snap["status"] == result["status"] == status
                if t == 900:
                    assert result["current"]["deficit"] == 33
            assert (
                await client.call_tool("analyze_match", {"session_id": "absent"})
            ).structuredContent["status"] == "unknown_session"
            assert (
                await client.call_tool(
                    "get_metric_series",
                    {
                        "session_id": "demo",
                        "metric": "last_hits",
                        "start_s": 10,
                        "end_s": 0,
                    },
                )
            ).isError

    asyncio.run(asyncio.wait_for(run(), 10))


def test_baseline_excludes_current_and_demo():
    current = replay(900)
    current.source = "live"
    current.id = "live"
    history = [current, replay(900)]
    for i in range(3):
        m = Match(str(i), current.hero, "live")
        for t in range(720, 901, 30):
            m.ingest(Packet.model_validate(packet(t, t // 10)))
        m.complete = True
        history.append(m)
    assert analyze(current, history[:-1])["status"] == "insufficient_baseline"
    row = analyze(current, history)["current"]
    assert (row["n"], row["median"], row["deficit"]) == (3, 6, 33)


def test_commit_retry_sessions_and_profiles(tmp_path, monkeypatch):
    import json
    import runpy

    path = tmp_path / "history.db"
    secret = "unit-test-" * 4
    monkeypatch.setenv("GSI_TOKEN", secret)
    monkeypatch.setenv("COACH_DB", str(path))

    def client():
        return TestClient(
            runpy.run_module("app")["app"], base_url="http://localhost:8000"
        )

    def send(mid, t, final=False, player="accountA"):
        p = packet(t, t // 10)
        p["map"]["matchid"] = mid
        if final:
            p["map"]["game_state"] = "DOTA_GAMERULES_STATE_POST_GAME"
        p["player"]["steamid"] = player
        p["auth"] = {"token": secret}
        return c.post("/gsi", json=p).status_code

    def snapshot():
        with c.websocket_connect("ws://localhost:8000/ws") as ws:
            return ws.receive_json()

    with client() as c, sqlite3.connect(path) as db:
        assert send(201, 0) == 204
        first = snapshot()["session_id"]
        db.execute(
            "CREATE TRIGGER fail BEFORE INSERT ON observations BEGIN SELECT RAISE(ABORT,'test'); END"
        )
        assert send(201, 30, True) == 503
        assert snapshot()["clock"] == 0 and not snapshot()["complete"]
        db.execute("DROP TRIGGER fail")
        assert send(201, 30, True) == 204
        assert snapshot()["complete"]
        assert send(202, 0) == 204
        assert send(203, 10) == 204
        assert send(202, 30, True) == 204
        assert send(200, 3000, True) == 204
        assert send(199, 200) == 204
        assert send(203, 20) == 204
        assert snapshot()["clock"] == 20
        assert send(203, 30, player="accountB") == 409
        assert (
            sum(
                json.loads(r[0])["complete"]
                for r in db.execute("SELECT data FROM sessions")
            )
            == 2
        )
        assert (
            db.execute(
                "SELECT count(*) FROM observations WHERE session=?", (first,)
            ).fetchone()[0]
            == 2
        )
    db.close()
    with client() as c:
        assert send(203, 20) == 204
        assert snapshot()["clock"] == 20
        assert send(204, 0, player="accountB") == 204
        assert snapshot()["clock"] == 0


@pytest.mark.parametrize("count,expected", [(17, "below"), (0, "on_target")])
def test_exact_targets_and_isolated_history(count, expected):
    def game(key, total, profile):
        m = Match(key, "axe", "live", profile=profile)
        for t in range(0, 181, 30):
            m.ingest(Packet.model_validate(packet(t, t * total // 180)))
        m.complete = True
        return m

    current = game("a", 12, "one")
    others = [game(str(i), count, "two") for i in range(3)]
    assert analyze(current, others)["status"] == "insufficient_baseline"
    current.profile = "two"
    result = analyze(current, others)
    assert result["status"] == expected
    assert result["current"]["target"] == count
    assert result["current"]["difference"] == 12 - count
    assert others[0].counts() is others[0].counts()
