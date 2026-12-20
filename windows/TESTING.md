# Windows x64 agent checks

**Inputs** — Windows 10 or 11, standard user, requested release tag or CI run, DotaCoach.exe and SHA256SUMS.txt from that build. Record the exact revision. Read [agent rules](../AGENTS.md) before reporting. No repository write access is needed.

**Stop conditions** — Compare Get-FileHash -Algorithm SHA256 with the published digest before launch. Stop on mismatch, missing digest or Windows protection blocking execution. Record the warning. Never disable Defender or SmartScreen. If port 8000 is occupied, report the conflict and leave the existing process alone.

## Offline demo

| ID | Action | Expected result |
| --- | --- | --- |
| W1 | Launch from a path containing spaces and Cyrillic characters | GUI opens without console, elevation or autostart registration |
| W2 | Select “Демо без игры” | Browser opens http://127.0.0.1:8000 with a synthetic label |
| W3 | Select “Спад”, then “Восстановление” | At 15:00, 4 LH/min and 33% below median. At 18:00, 8 LH/min and recovery |
| W4 | Refresh, close the tab, then use “Открыть панель” | The paused time persists and the first snapshot shows the current state |
| W5 | Select “Выйти”, check the port and relaunch | Server releases port 8000 and the second launch succeeds |

## MCP client

With owner consent, follow the [client configuration](../README.md#подключение-mcp) and preserve existing settings. Use synthetic data because cloud clients may forward tool results. Pause at 15:00 before comparing results.

- list_matches() returns the demo session.
- analyze_match() matches W3 at both checkpoints.
- get_metric_series(session_id="demo", metric="last_hits", start_s=720, end_s=900) starts at 84 and ends at 96.
- get_item_timings(session_id="demo") reports first possession and leaves purchases unknown.

## Player mode

Requires owner consent and a practice lobby. Skip when unavailable. Never use competitive play.

1. Relaunch, select “Подключить Dota 2” and verify the detected installation. If necessary select game/bin/win64/dota2.exe. Confirm that setup preserves any conflicting config.
2. Have the owner add -gamestateintegration to Steam launch options, preserving existing arguments, and restart Dota 2.
3. Join as a player. Compare clock and last hits with the game. Verify pause and resume. After a telemetry interruption exceeding 10 seconds, expect stale status and no advice. Verify recovery and a final summary after POST_GAME.

## Handoff

Report in Russian. Include Windows version, build, each check's PASS / FAIL / SKIP, expected and actual results, reproduction steps and skipped reasons. Separate demo and live evidence. Redact paths, names and account data. Exclude tokens, configs, databases, raw packets and full logs. Include model co-authorship per AGENTS.md. Show the owner the report before publication.
