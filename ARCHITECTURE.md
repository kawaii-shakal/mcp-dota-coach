# Dota Coach architecture

Scope: current behavior in this checkout. Update affected sections in the same PR as the code. Use [AGENTS.md](AGENTS.md) for contributor rules and [README.md](README.md) for setup. Treat proposals, including [tiered history](https://github.com/kawaii-shakal/mcp-dota-coach/pull/5), as design discussions until implemented.

## Change map

| Concern | Entry points | Verification |
| --- | --- | --- |
| GSI and session lifecycle | [app.py](app.py) — ingest, lifespan, resolve, visible_matches | [test_coach.py](test_coach.py) |
| Normalization, replay, windows and baselines | [telemetry.py](telemetry.py) — Packet, Match, replay, analyze | test_coach.py, demo checkpoints below |
| Dashboard and WebSocket | app.py — socket, tick → [ui/main.tsx](ui/main.tsx) — App, Graph → [ui/style.css](ui/style.css) | UI build and browser |
| Read-only MCP | app.py — FastMCP tools, lifespan | test_coach.py — test_streamable |
| Windows setup and server | [windows/desktop.py](windows/desktop.py), [GSI template](gamestate_integration_coach.cfg.example) | [test_desktop.py](test_desktop.py), [Windows checks](windows/TESTING.md) |
| Packaging | [Dockerfile](Dockerfile), [compose.yaml](compose.yaml), [windows/build.py](windows/build.py), [windows/launcher.go](windows/launcher.go) | [Windows workflow](.github/workflows/windows.yml), Compose build |

## Runtime and ingress

One FastAPI/Uvicorn process owns the active match, history cache and replay controls. Keep one worker. The dashboard, GSI and MCP share a loopback port (default 8000). Validate Host and same-origin browser requests. Compose publishes only on host loopback. Local dashboard and MCP rely on a trusted computer. Remote deployment would require HTTPS and separate read-only authentication.

- Empty GSI_TOKEN selects synthetic replay. POST /gsi is disabled. The demo starts paused at 15:00. WebSocket commands affect all clients. tick advances ten game seconds per second during playback. Seeking reconstructs the match without persistence.
- A configured token selects player mode. Start with no active match. POST /gsi caps the body at 64 KiB, verifies auth.token, validates Packet and rejects nested player teams. Require a positive match ID, player identity, hero and game clock. Item slots 0–8 record first observed possession.
- Both paths use Packet and Match.ingest. Game seconds order observations. A duplicate second replaces the last sample. Older seconds and updates to completed matches are ignored. Receipt timestamps support persistence. Monotonic time measures live freshness.

## SQLite and session boundaries

COACH_DB defaults to coach.db. sessions holds metadata and first item observations. observations uses (session, t) as its key. Stage the changed tail and commit metadata and observation together before publishing state. On SQLite write failure, respond 503 and allow retry.

The profile is a local HMAC of Steam ID keyed by the GSI token. Session IDs derive from token and match ID. Token rotation changes both. Reject profile or hero changes within a session. Keep raw identifiers, profiles and credentials out of tool results.

Startup loads up to 100 recent sessions with profiles across all players. Older records and unassigned alpha.1 records stay on disk. A new packet is required to resume. MCP history is scoped to the current profile. Active state assumes increasing match numbers during a run. A delayed POST_GAME can finalize a known previous session without changing the active one.

## Shared analysis

Match.series requires both endpoints of a 180-game-second interval, nonnegative game time, known nondecreasing counts and gaps of at most 30 seconds. Rate = 60 × change in cumulative last hits / elapsed game seconds. Cache completed count deltas with Match.counts.

Compare identical intervals from at least three other completed live sessions for the same profile and hero. Role, patch and mode are currently unavailable. Compute the median from counts before rounding. Round the target up to whole creeps. A zero median supports an absolute difference only. Missing data stays unknown.

| Synthetic checkpoint | Expected evidence |
| --- | --- |
| 15:00 | 84 → 96 from 12:00, 4 LH/min vs synthetic 6, 33% below, cause unknown |
| 18:00 | 8 LH/min over the latest three minutes, recovered |

## Consumers

- GET / serves ui/dist. /ws sends an immediate snapshot and refreshes on commands or a one-second timeout. Suppress advice after 10 seconds without live packets. A completed match remains visible as a summary.
- /mcp serves read-only Streamable HTTP. analyze_match defaults to the active unfinished session and searches a 300-second horizon for complete 180-second windows. Use an explicit session ID for a completed match. Distinguish unknown session, no active match, stale data and insufficient coverage or baseline.
- list_matches returns recent metadata. get_metric_series accepts last_hits or lh_per_min over at most 600 seconds. get_item_timings reports first possession and available medians. Only the client selects a model. Registering an endpoint schedules no analysis.

## Distribution

The Windows builder bundles the UI, Python runtime, selected Windows dependencies and application files. The Go launcher extracts into a temporary directory and runs pythonw. Keep new runtime files in both packaging paths. The desktop reserves the port before setup, creates a fresh server per launch and stores persistent data under %LOCALAPPDATA%\DotaCoach. Closing the launcher stops the server. No Windows autostart.

GitHub Actions fetches SHA-256 Git refs, tests on Windows, builds the EXE and runs its dashboard and MCP smoke test. PR and manual runs produce artifacts. Version tags matching v* publish the checked binary and SHA256SUMS.txt. A hyphenated tag produces a prerelease.
