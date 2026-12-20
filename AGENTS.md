# Dota 2 Telemetry Coach

These instructions apply to coding agents working anywhere in this repository. They describe the intended product. Inspect the current code, tests, manifests and nested instructions before assuming a component exists.

## Updating AGENTS.md

Write all updates to `AGENTS.md` in English. Submit them in a dedicated pull request that changes only `AGENTS.md`.

## Product goal

Build a self-hosted web dashboard for a player's second monitor. At a glance, the player should see where their performance changed, when it changed, how it compares with a relevant baseline and what to practice next. Keep the dashboard useful with no model, API key, GPU or internet connection.

Use player-side Dota 2 Game State Integration (GSI) for live input. Support recorded telemetry for development and review. Exclude screen capture, computer vision, overlays, voice, process inspection, hidden information and game input automation. Never mix spectator data into a live player session. Develop against fixtures and practice lobbies. Verify applicable Valve rules before recommending live assistance in competitive play.

## Delivery order

Work on the requested feature. For a new repository, start with the first runnable slice below. Keep each slice independently testable.

1. Replay a sanitized or clearly labeled synthetic match through the same ingestion path as live GSI. Show match time, data freshness, last hits and a rolling farm chart in the browser. Include a visible slowdown and a recovery. Expose the same analysis through the MCP endpoint in this first slice.
2. Add authenticated live ingestion, local match storage, reconnect support and personal baselines. Document GSI setup and how to capture a redacted player-mode sample.
3. Add reproducible benchmark imports, item milestones and configurable alerts. Show the evidence behind every comparison.
4. Extend the dashboard and MCP tools with post-match summaries and recurring patterns across comparable matches.

For a greenfield implementation, prefer Python, FastAPI, PostgreSQL, React, TypeScript, ECharts, WebSocket and Docker Compose. Follow established repository conventions when available. Keep ingestion, analytics, storage, coaching and presentation separate within one deployable application where practical. Expose analytics to external agents through MCP. Keep all model selection, credentials and inference in the client.

## Telemetry and analytics

- Validate payload size, shape and authentication at ingress. Bind to loopback by default. Strip authentication and personal identifiers before recording fixtures. Keep credentials out of logs, browser bundles and model requests.
- Normalize packets into versioned observations with a session ID, game clock, receipt time, source and field availability. Verify field names and semantics using player-mode samples. Preserve missing values as unknown. Never substitute zero for missing data.
- Use game time for performance windows and a monotonic clock for connection health and request deadlines. Handle pregame, pauses, repeated packets, delayed samples, reconnects, replay seeks and match boundaries. Reset windows and pending advice when sessions change.
- Keep calculations deterministic. For a valid interval, last hits per minute equals 60 times the change in cumulative last hits divided by elapsed game seconds. Reject nonpositive intervals, counter resets and excessive gaps. Document window coverage requirements.
- Keep match-average GPM separate from recent income. Spending changes wallet gold. Never derive income from wallet changes alone or label wallet gold as net worth. Hide unsupported metrics and explain why.
- Record the first observed possession of an item separately from a verified purchase. Show an ETA only with reliable remaining cost and income data. State assumptions and withdraw stale estimates.
- A decline in last hits is observable. An unsafe route, a fight or a missed stack requires independent evidence. Never infer map movements from economic counters.

## Comparisons and alerts

Start with the player's completed matches. Keep the current match out of its baseline. Match hero, role, patch, mode and game minute where available. Allow manual role selection. For external cohorts, verify source permissions, fields, rate limits and rank coverage before implementing imports. Cache imports outside the live path.

Display metric units, cohort filters, sample count, data source and percentile or target. Compare identical time windows. Define minimum sample sizes and explicit fallback cohorts. Show insufficient data when no valid comparison exists. Keep synthetic benchmarks visibly labeled and isolated from real history.

Use typed rules with allowlisted metrics, thresholds, persistence, recovery, cooldown, severity and expiry. Never execute arbitrary expressions from configuration. Deduplicate by session and rule. Suppress performance alerts during telemetry gaps. Show the highest-priority active issue first and clear it on recovery.

**Example acceptance scenario.** From 12:00 to 15:00, last hits rise from 84 to 96. The recent rate is 4 LH/min. Against a synthetic median of 6 LH/min for the same interval, show a 33% shortfall. With no supporting evidence, leave the cause unknown. Replaying identical packets must produce the same metric and rule transitions with every model configuration.

## Connect an external agent by URL

A player should be able to register one custom MCP server in Antigravity or another compatible client, then ask "Where did my farm drop in the last five minutes?" The client chooses its model, including GPT, Gemini or a local model where supported. The service must never call an LLM. Keep provider SDKs, model keys and prompt orchestration out of the application.

Implement a read-only MCP server using Streamable HTTP at `/mcp`. Use a maintained MCP SDK. Publish the exact endpoint with a copy button on the dashboard. For a client running on the same machine, use this example Antigravity configuration in `mcp_config.json`.

```json
{
  "mcpServers": {
    "dota-coach": {
      "serverUrl": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

Keep the GSI receiver and the dashboard on separate routes. Bind to loopback by default and validate HTTP Host and Origin. For clients on another machine, document a reachable HTTPS endpoint and enforce separate read-only authentication. Never embed secrets in URLs. Explain that a cloud-backed client may send tool results to its model provider.

### Read-only tools

- `analyze_match(session_id?, window_seconds=300)` is the primary entry point. Default to the active match. Return a compact summary, largest supported deviations, exact game-time intervals, observed and reference values, units, recovery status, evidence and limitations in one call.
- `list_matches(limit=10)` returns recent session IDs, heroes, roles, durations and source labels for follow-up queries.
- `get_metric_series(session_id, metric, start_s, end_s)` returns bounded time buckets for an allowlisted metric.
- `get_item_timings(session_id)` compares observed milestones to available benchmarks and marks uncertainty.

Use typed schemas and bounded inputs. Return a human-readable summary and structured data from the same analytics functions as the dashboard. Include source, session ID, game clock, freshness and sample coverage. Distinguish no active match, stale telemetry and insufficient baseline. Never silently substitute a replay or an older match. Exclude raw GSI packets, identifiers tied to real accounts, credentials and arbitrary database access.

Describe each tool clearly enough for the client to discover it without a custom system prompt. Encourage the client to cite measured intervals, distinguish hypotheses from evidence and suggest one practice goal in the player's language. Keep live alerts on the dashboard independent of agent requests. Registering the URL alone does not schedule background analysis.

## Verification and handoff

- Use fixture-driven tests with a controllable clock. Cover exact window boundaries, missing fields, spending, duplicates, pauses, disconnects, recovery and session changes. Verify that a fresh browser receives the current snapshot before incremental updates.
- Test MCP initialization, tool discovery and calls through a real Streamable HTTP client against the replay fixture. Assert that the dashboard and analyze_match agree on the 33% shortfall and subsequent recovery. Test missing sessions, stale data, invalid ranges, authentication and redaction. Verify offline operation without model traffic.
- Keep default tests independent of Dota 2, paid APIs and local model servers. Make live integration tests opt-in. Check the dashboard at desktop resolution, including stale data, empty history and recovery. Use text and icons alongside color.
- Maintain a README with working startup, replay, test and configuration commands as tooling lands. Provide a secret-free example environment file and migrations for schema changes.
- Before handing off a change, run relevant repository checks. Report what changed, checks actually run, remaining assumptions and any behavior still awaiting real player telemetry. Never present a fixture demonstration as live verification.
