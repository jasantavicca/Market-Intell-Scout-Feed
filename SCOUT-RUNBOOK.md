# Tactical Scout — Shared Runbook (ChatGPT or Muse)

Purpose: one process, two possible operators. The feed file is the product;
who writes it is interchangeable. Written 2026-11-24 at Joseph's direction.
Governance updated 2026-12-09 at Joseph's direction to mirror the
restrictions enforced by the repo's code (`scout/schema.py`,
`scout/runner.py`, `scout/publish.py` in Market-Intell-Scout-Feed) —
where this runbook and the code ever disagree, the code is what the
workflow enforces; flag the disagreement to Joseph, do not improvise.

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
- Use the shared gated publisher (`scout/publish.py`) when its
  repository-scoped token is available. It refuses to publish when
  `main` has moved since the candidate was built (expected-head
  check) — rebuild from current `main` instead of overwriting.
- Writes are limited to `scout-latest.json` and `.scout/heartbeat.json`.
  Even a heartbeat-only write must validate the existing feed first.
- Every publication is verified by strict validation of the actual
  GitHub `main` read-back, without normalization, and a comparison of
  intended vs. published objects.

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

## Write protocol

1. Read the current `scout-latest.json` on `main` (note its SHA and
   `last_checked_at`). If it already covers this slot, stop.
2. Run the sweep; build the new file content in full (schema above).
   **Count-assert before anything else: `items` length must be 1–5
   (see Publication restrictions). If it is over 5, trim the oldest /
   least current items until it is 5 — do not commit an over-cap file
   and hope; the workflow will reject it.**
3. **Mandatory validation gate for BOTH ChatGPT and Muse:** use the shared
   publisher when its repository-scoped token is available. When unavailable,
   the authenticated GitHub connector is an authorized alternative ONLY if
   the operator executes equivalent normalization and complete strict validation
   before the SHA-conditional contents update, and strict validation of the
   actual readback without normalization. Fetch the shared validator and apply
   all its checks; if equivalence cannot be established, fail closed.
   Never publish an unvalidated candidate. Preserve quiet-run items exactly.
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
