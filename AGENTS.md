# Dota Coach agent instructions

Scope: entire repository. Build an offline, self-hosted second-monitor dashboard that shows what changed, when, against which baseline and what to practice next.

## Start here

1. Inspect the target revision, working tree and any nested instructions. Verify assumptions against code, tests and manifests.
2. Use the [architecture change map](ARCHITECTURE.md) to find the relevant files, contracts and checks. Read only the sections relevant to the task.
3. Use [README.md](README.md) for setup and [Windows checks](windows/TESTING.md) for packaged builds. Treat draft proposals as unimplemented until verified.

## Change boundaries

- Write updates to AGENTS.md in English. Submit them in a dedicated PR changing only AGENTS.md.
- Keep ARCHITECTURE.md accurate in the **same PR as the code** whenever changes affect component ownership, data flow, interfaces, trust boundaries, storage, analytics semantics, packaging or deployment. Check the map and affected sections before handoff. Skip edits if the document remains accurate.
- Keep setup commands and secret-free examples current. Include migrations for schema changes. Keep each requested slice independently testable.

## Model co-authorship

Credit the actual contributing model in every agent-authored commit, PR, issue, review, inline finding, comment, reply, release note and report. Apply this to each standalone contribution, including follow-ups.

- Commits: append a Git trailer after a blank line. Preserve existing credits through amends, merges and squashes you control. Use one trailer per contributing model.
- GitHub text and reports: end the body with the same visible credit. GitHub parses co-author trailers in commits only. A PR footer does not cover separate comments.
- Use the runtime-provided model name and the provider's known attribution address. Example for this Codex model:

```text
Co-authored-by: Codex (GPT-6) <noreply@openai.com>
```

Use your own identity. If the exact model is unavailable, use the verified agent name. Never invent model versions or addresses. For text without a known address, credit the name alone. Preserve human authorship.

## Product constraints

- Accept player-side Dota 2 GSI and clearly labeled fixtures. Isolate spectator data, replays and real history. Exclude screen capture, vision, overlays, voice, process inspection, hidden information and game input automation. Verify Valve rules before recommending competitive use.
- Keep the service offline-capable without API keys, GPU or inference. Keep model selection, credentials, provider SDKs and prompts in the client. Never call an LLM from the service.
- Validate input size, shape, authentication, Host and Origin. Bind to loopback by default. Keep secrets and personal identifiers out of logs, fixtures, browser bundles and tool results. Require HTTPS and separate read-only authorization before enabling remote access. Never place secrets in URLs.
- Share deterministic analytics between UI and read-only MCP. Bound tool inputs and allowlist metrics. Return a concise summary, structured evidence, source, session, interval, units, freshness, coverage and limitations. Never substitute a different session silently. Encourage clients to cite intervals and suggest one practice goal in the player's language.
- Use game time for performance and monotonic time for freshness and deadlines. Reset windows and advice at session boundaries. Preserve missing values as unknown. Distinguish observations from causes. Never infer routes or fights from economic counters.
- Separate match-average GPM, recent income, wallet gold and net worth. Spending alone cannot establish income. Distinguish possession from purchase. Require reliable cost and income for ETAs and withdraw stale estimates.
- Compare identical windows. Exclude the current match. Show filters, source, sample size and target. Match hero, role, patch, mode and minute when available. Support manual role selection when adding role filters. Define minimum samples and explicit fallbacks. Label synthetic benchmarks.
- For benchmark imports, verify permissions, rate limits, field semantics and rank coverage. Cache imports outside live ingestion. For alerts, use typed allowlisted rules with thresholds, persistence, recovery, cooldown, severity and expiry. Never execute configured expressions. Deduplicate by session and rule, suppress stale alerts and show the highest priority first.

## Verify and hand off

| Change | Checks from repository root |
| --- | --- |
| All | Review the complete diff, check documentation impact and run `git diff --check` |
| Python, storage or MCP | `python -m pytest -q` with installed dependencies |
| UI | `npm --prefix ui ci` then `npm --prefix ui run build`. Check desktop layout, empty history, first snapshot, stale state and recovery. Pair color with text or icons |
| Windows | Follow [Windows checks](windows/TESTING.md). Distinguish native Windows, Wine and actual player telemetry |

Keep default tests offline and live tests opt-in. Use fixtures and controllable clocks for boundaries, gaps, pauses, duplicates, spending, retries, redaction and session changes. Verify MCP initialization, discovery and calls over real Streamable HTTP. Check invalid ranges, authentication and missing sessions. Compare browser and MCP results at the [demo checkpoints](ARCHITECTURE.md#shared-analysis).

Report changes, checks actually run, failures, assumptions and remaining live validation. Keep fixtures separate from live evidence. Include the model credit.
