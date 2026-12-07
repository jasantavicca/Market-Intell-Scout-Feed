# Tactical Scout — Shared Runbook (ChatGPT or Muse)

Purpose: one process, two possible operators. The feed file is the product;
who writes it is interchangeable. Written 2026-11-24 at Joseph's direction.

## Roles (standing)

- **Primary:** ChatGPT's scheduled automation runs the Scout hourly.
- **Automatic fallback (Joseph, 2026-11-24):** Muse does nothing while the
  automation is landing its files. If a slot is missed/unverified past the
  watchdog's 20-minute grace, Muse runs that slot AUTOMATICALLY — no call
  from Joseph needed (cron `scout-fallback`, hourly at ~:55 ET). Joseph is
  notified only when a fallback ran or something is broken. A manual push
  on Joseph's call remains available anytime.
- **Never both for the same slot.** Before writing, the operator reads the
  current feed: if `last_checked_at` already covers the slot being run,
  stand down — the other operator got there first.

## Schedule

- Daily (weekends included), hourly at :30, 09:30–16:30 America/Detroit
  (8 slots/day).
- Each slot: one research sweep, one feed write, one read-back verification.

## The feed contract (do not change without Joseph's approval)

- Repo: `jasantavicca/Market-Intell-Scout-Feed` (public), branch `main`.
- File: `scout-latest.json`, `feed_version: "scout-feed-v1"`.
- Top level: `feed_version`, `generated_at`, `as_of_et`, `items`,
  `last_checked_at`, `last_check_status`.
- Item fields: `id` (`scout-YYYYMMDD-HHMM-<slug>`), `observed_at`, `title`,
  `summary`, `tickers`, `sectors`, `evidence_grade`, `observations`
  (label/value pairs), `key_finding`, `sources`, `status`, `supersedes`.
- The site panel renders this file as-is; a schema change breaks the panel.

## Heartbeat rule (what the watchdog judges)

- EVERY run updates `last_checked_at` (ISO-8601 with ET offset) and
  `last_check_status` — `"new_findings"` or `"no_new_findings"` — and
  commits, even when the sweep found nothing. A quiet run is a completed
  check; the heartbeat fields are how anyone can prove it.
- `generated_at` / `as_of_et` move with the write.
- Items list carries the current findings set; a no-findings run leaves
  the items as they were and only the heartbeat changes.

## Research sweep (per slot)

- Scope: breaking moves in stocks, sectors, and commodities; market-moving
  news since the previous slot — leadership/governance shocks, M&A,
  regulatory/export-control actions, large premarket/intraday moves,
  commodity dislocations.
- Every item checked against at least two independent sources, primary
  source preferred (company announcement, official release, filing).
  Single-source items are graded accordingly, never upgraded silently.
- Evidence grades are exactly `confirmed`, `corroborated`, `single-source`,
  and `unverified`. Serialization normalizes recognized case, whitespace and
  underscore variants (including `single_source`); unknown grades fail closed.
  Normalization must never upgrade evidence. Label premarket figures as premarket.
- Separate reported fact from inference in the summary; flag what remains
  unresolved (investigations, pending responses, unverified scope).

## Write protocol

1. Read the current `scout-latest.json` on `main` (note its SHA and
   `last_checked_at`). If it already covers this slot, stop.
2. Run the sweep; build the new file content in full (schema above).
3. **Mandatory executable gate for BOTH ChatGPT and Muse, including fallback,
   manual and quiet runs:** use `scout/publish.py candidate.json --expected-head
   <SHA>` with the repository-scoped `GITHUB_TOKEN` in the environment. Do not
   commit feed JSON directly through the contents API or a raw git command.
   The publisher serializes and normalizes recognized evidence-grade spellings,
   then strictly validates the COMPLETE serialized feed, including retained
   items, all approved fields, source rows/HTTP(S) URLs and Detroit timestamps.
   `--validate-only` checks a candidate without publishing it.
4. An uncorrectable violation must fail before creating a tree or commit. Keep
   the previous valid feed and public heartbeat. Do not stamp a failed research
   pass as quiet/successful, drop a bad item, or change its evidence meaning.
   Successful publication uses a non-forced atomic commit and runs the SAME
   strict validator on actual GitHub main readback, without normalization, then
   compares intended and published objects. A mismatch or invalid readback is
   failure; do not claim success or send a successful external heartbeat.
5. Report to Joseph in main chat only when: a manual push was called and
   completed, a write failed, or the read-back disagrees. Routine
   automated slots stay silent (the watchdog reports misses on its own).

## Manual push (Muse, on Joseph's call)

- Joseph's call names the slot(s) to cover — usually the missed slot(s)
  only, not the whole day.
- Muse runs the sweep for the current time (news is weighed as of now,
  not reconstructed for the missed hour), writes per the protocol, and
  confirms completion in main chat with the commit and read-back result.
- The watchdog closes its incident on the next verified check; Muse does
  not edit the watchdog's state or logs as part of a manual push.

## Boundaries

- Observation and publication only: the Scout never trades, never
  recommends, and its items carry evidence grades precisely because they
  are intraday and not the daily edition.
- No AI names in the feed content.
- Governance changes (schema, schedule, grades, this runbook) go through
  Joseph — proposal, his word, then land.


## Reliability gate verification (December 7, 2026)

- Regression checks: `python3 -m unittest discover -s tests -v` and
  `node tests/test-consumer.cjs`. These checks use fixtures and cost no research
  credits. The consumer regression runs the validator captured from the actual
  live homepage, including the Eupraxia `single_source` whole-feed failure.
- The GitHub scheduled runner calls this gate in `GitHub.publish`, not merely
  in tests. Quiet runs and heartbeat-only probes also validate the feed.
- External ChatGPT scheduled tasks and Muse fallback must execute the shared
  publisher; runbook text alone does not prove those task definitions changed.
  Verify their saved instructions and first real readback before declaring
  end-to-end coverage. Never enable a second research publisher as a workaround.
