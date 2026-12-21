# Per-player match history and post-match compaction

**Status** — Draft for discussion. This proposal changes no stored data.

## Goal

Keep live analysis responsive as a player accumulates thousands of matches. Let the dashboard and MCP compare the last 25, last 100 and all completed matches without loading years of observations.

Today, startup reads the latest 100 sessions across all profiles and loads their observations into memory. Older rows remain in SQLite. A frequent player can crowd another player's matches out of the cache. Rotating the GSI token also changes the profile key.

## Retention and comparison windows

Rank completed player matches within each profile by completion time, breaking ties with the local session ID. Exclude unfinished matches and synthetic replays. Keep the active session at full resolution regardless of rank.

| Rank within profile | Tier | Retained detail |
| --- | --- | --- |
| 1–25 | Hot | Original observations, item events and summary |
| 26–100 | Warm | Minute checkpoints, coverage, valid three-minute windows ending at whole minutes, item milestones and summary |
| 101 onward | Cold | Compact per-match summary and contribution to lifetime statistics |

Create a summary for every completed match. Retain the local ID, completion time, hero, duration, final last hits, last hits at 10, 20 and 30 minutes, first observed item times, coverage and metric version. Store role, patch and mode when available. Missing values stay unknown. First possession does not establish a purchase time.

Apply profile and cohort filters **before** selecting the newest 25 or 100 summaries. A player with 25 Juggernaut games spread across 500 matches can still compare those 25 games at minute 10. Only some support a second-by-second chart. Report the selected count, valid sample count, units, resolution, filters and data freshness for each metric. Do not silently replace missing observations with older matches.

For a 12:00–15:00 window, retain the observed change from 84 to 96 as 12 last hits over 180 seconds. Validate both endpoints, counter continuity and the 30-second gap limit before discarding raw samples. A minute checkpoint cannot establish the rate at 15:07. Use only exact matches for that interval and report insufficient data below three valid comparisons. Never include the current session in its own baseline.

## SQLite and profile identity

- Use a stable random local profile ID. Map an incoming Steam ID to it with a keyed digest using an installation secret independent of GSI authentication. Keep the secret outside the database and out of logs and MCP results. Scope session lookup and every query to the profile.
- Index summaries by profile, completion time and session ID, with a second index including hero before completion time. Load active observations on demand and bound the in-memory cache independently of retention.
- Keep minute samples and item milestones keyed by profile and session. Store a durable job per profile, session and processing version.
- Maintain lifetime aggregates across **all** tiers. Group by profile, cohort, metric, game-time window and version. Record valid and missing counts, sums and value frequencies for discrete metrics such as last hits. Compute exact medians from frequencies. Never average medians. For uncommon filters, query indexed summaries on demand.
- Keep aggregates rebuildable from summaries. Limit lifetime metrics to facts preserved in those summaries. A new metric requiring discarded data must declare its earliest supported match.

## Post-match worker

1. Commit the final observation, completed state and pending job in one transaction. Return promptly to GSI ingestion.
2. A local worker with its own SQLite connection claims the job with an expiring lease. Resume pending and expired jobs on application startup. No separate service or Windows autostart is required.
3. Compute the summary outside the write transaction. Recheck the source version, then commit the summary, aggregate contribution and job completion together. A unique contribution key prevents duplicate final packets or retries from increasing totals. For corrections, replace the previous contribution atomically.
4. Reconcile retention by profile in small batches. Recompute ranks after late completions. Verify the replacement records and their version before deleting finer detail in the same transaction. Moving a match between tiers never adds a second lifetime contribution.
5. Invalidate affected caches after commit. While work is pending, expose the last processed time and pending count. Retry transient failures with backoff. Preserve the original data on failure and yield to live writes.

## Rollout and verification

1. Add versioned tables and indexes. Back up the database before migration. Link alpha.2 profiles only when the existing token and a matching player packet verify ownership. Keep unlinked and alpha.1 history separate. Never assign it to the first player who connects.
2. Backfill summaries in resumable batches with deletion disabled. Compare live and historical results against full-resolution fixtures. Use the last recorded receipt time as an explicitly marked estimate when completion time is unavailable.
3. Start with a dry run reporting rows and bytes eligible for compaction. Enable deletion only after parity checks and a tested restore. SQLite can reuse freed pages even if the database file does not shrink immediately.
4. Test ranks 25/26 and 100/101, sparse hero history, two accounts, token rotation, duplicate and delayed final packets, missing endpoints, counter resets, interrupted writes and restart. Verify that replay data never enters player statistics.
5. Benchmark startup, peak memory, disk usage and p95 GSI and MCP latency at 25, 100 and 10,000 matches. Compare cold and warm caches during compaction. Check that live ticks do not scan the full history.

## Decisions for review

- Should players be able to pin individual matches at full resolution outside the 25-match quota?
- Should compaction require an explicit opt-in before the first irreversible deletion?
- Which additional checkpoints justify permanent storage beyond minutes 10, 20 and 30?
