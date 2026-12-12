# Tactical Scout — Shared Runbook (v1.0)

The public feed and exact-slot receipt are the publication deliverables.
ChatGPT is the sole scheduled primary. Muse independently monitors and
has standing authority to recover an eligible slot after the 20-minute grace
window. One verified publication closes an exact slot. The standby GitHub
research runner and repository watchdog are retired at coordinated cutover.
CI and the shared validation code remain.

Use [RUNNER.md](RUNNER.md) for the publisher, receipt, recovery and cutover
protocol. The public feed contract below governs every operator.

## Schedule

- Daily (weekends included), hourly at :30 from 07:30 through 20:30
  America/Detroit, inclusive (14 slots/day).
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

### Publication restrictions (enforced by the code — every write must comply)

Source of truth: `scout/schema.py` (`validate_feed` / `validate_item`),
`scout/runner.py` (`compose` / `validate_item`), `scout/publish.py`.
The GitHub workflow runs the test suite against these rules on every
push touching the feed; a violating file fails validation.

Feed level:
- Exactly the six top-level keys above — no more, no fewer.
  `feed_version` must be exactly `"scout-feed-v1"`.
- **`items` must contain between 1 and 5 items — never more than 5.**
  (Root cause of the 2026-12-09 workflow #88 failure: the fallback
  carried 9 items because this cap was missing from this runbook.)
  When new findings would push the list past 5, the newest findings
  win and the oldest / least current items drop off.
- `generated_at` and `last_checked_at` must be ISO-8601 timestamps
  carrying the America/Detroit offset; `last_checked_at` must not be
  earlier than `generated_at`.
- `last_check_status` is exactly `"new_findings"` or `"no_new_findings"`.

Item level:
- Exactly the twelve item keys above — no more, no fewer.
- `id` must match `scout-YYYYMMDD-HHMM-<slug>` (slug: lowercase
  letters, digits, hyphens). No duplicate IDs in the feed.
- `observed_at` must be an ISO-8601 timestamp with the Detroit offset,
  must not be later than the run's `last_checked_at`, and (runner rule)
  must fall within 30 minutes of the run's clock — never manufacture
  historical observations.
- `title`, `summary`, `key_finding` must be non-empty text.
  `summary` is at most 85 words (research instructions target 2–4
  plain-English sentences, roughly 60 words).
- `tickers` and `sectors` are lists of non-empty strings (may be empty
  lists).
- `evidence_grade` is exactly one of `confirmed`, `corroborated`,
  `single-source`, `unverified`. Serialization normalizes only
  recognized grade-spelling variants (case, whitespace, underscores —
  e.g. `single_source` → `single-source`); unknown grades fail closed,
  normalization never upgrades evidence, and the strict read-back
  validation never normalizes. Grade discipline: intraday figures
  never receive `confirmed`; closing/settlement figures require two
  independently originating sources for `confirmed`; multiple
  syndications of the same report count as one source.
- `status` is exactly one of `new`, `updated`, `resolved`,
  `invalidated`.
- `supersedes` is `null` for a new item, otherwise the ID of an item
  in the current feed. Any status other than `new` requires a
  `supersedes`. Corrections are new entries superseding the prior ID —
  never silent rewrites of a published item.
- `observations` is a non-empty list; each entry has exactly `label`
  and `value`, both non-empty strings.
- `sources` is a non-empty list; each entry has exactly `title` and
  `url`, both non-empty strings. A URL must be http/https with a
  hostname, no credentials, no whitespace. The runner additionally
  requires at least one source per new item to be a working public
  HTTPS URL (resolves publicly, returns 200). No fabricated URLs,
  quotes, prices, or dates.
- An item whose ID or content already appears in the current feed is
  not republished with a new timestamp.
- A single run contributes at most 5 new findings; the published list
  is newest-first and capped at 5 total.

Publication mechanics:
- Use the shared v1 publisher and exact-slot receipts described in RUNNER.md.
- Publish the feed and receipt together in one conditional commit and verify
  strict GitHub readback without normalization. Use a fresh head and reconcile
  before retrying. A later public timestamp does not prove an earlier slot.

Research coverage (operational, not published):
- Every run researches all seven coverage groups — semiconductors/AI,
  software/networking, power/grid, healthcare, international,
  oil/shipping, macro/markets — even when nothing qualifies. An empty
  findings list is valid only after that full pass.

## Heartbeat rule (what the watchdog judges)

- EVERY run updates `last_checked_at` (ISO-8601 with ET offset) and
  `last_check_status` — `"new_findings"` or `"no_new_findings"` — and
  commits, even when the sweep found nothing. A quiet run is a completed
  check; the heartbeat fields are how anyone can prove it.
- `generated_at` / `as_of_et` move with the write.
- Items list carries the current findings set, trimmed to the 5-item
  cap (see Feed contract); a no-findings run leaves the items as they
  were and only the heartbeat changes.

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

## Research boundaries

Use the existing seven-group sweep, dated public evidence, and the stated
evidence-grade rules. Preserve the exact items on a quiet run. An incomplete
sweep or failed source check never advances the public heartbeat. Quiet and
recovered checks are recorded without routine owner alerts.
