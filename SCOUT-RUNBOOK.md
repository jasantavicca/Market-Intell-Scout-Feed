# Tactical Scout governance (v1.0)

Updated December 20, 2026.

[RUNNER.md](RUNNER.md) is the operating procedure for the scheduled
ChatGPT primary and Muse's independent monitoring and recovery. This
document defines research, evidence, and feed policy.

## Research mandate

Market research only. The former AI Trading Sandbox remains suspended.
Never simulate, initiate, approve, recommend, or record trades or track
former portfolio targets.

Every sweep covers semiconductors and AI infrastructure, software and
networking, data-center power/utilities/grid, healthcare and biotech,
international markets and ADRs, oil and shipping, and macro and markets.
An empty findings list requires a completed pass across all seven groups.

Look for notable movers, outsized dislocations, emerging sector rotation,
and fundamentally strong companies or funds temporarily depressed by news
or market conditions. Check consequential announcements, earnings and
other catalysts, regulatory and export-control actions, M&A, leadership
changes, breadth, rates, volatility, and macro and geopolitical developments.

Give oil early warning priority. Check Hormuz and Red Sea transit, MARAD
and UKMTO, tanker and freight stress, pipeline and refinery changes,
DOE/SPR and OFAC actions, credible escalation or de-escalation, Brent and
WTI, XLE and XOP relative strength, API and EIA data, and slower CFTC,
rig-count, IEA and OPEC indicators. Distinguish leading indicators,
market confirmation, verified physical-flow changes, and noise.

Seek two independently originating sources for each consequential finding,
prefer primary evidence, and grade single-source and unverified reports
accordingly. Distinguish reported facts from inference and label
premarket observations. Use dated public evidence. Keep credentials,
private notes, and subscriber data out of the public repository.

## Alert policy

Send market alerts for meaningful evidence-backed movers or unusually
compelling watch-list developments. Include the ticker or sector, move and
observation time, catalyst, fundamental assessment, significance, risks or
invalidation, next indicators, and credible source links. Keep the alert
concise and omit routine trading-policy footers. Quiet checks and recovered
transient failures are recorded without routine owner alerts. Follow the
incident handling in [RUNNER.md](RUNNER.md#recovery-and-alerts) for
publication problems.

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
`scout/runner.py` (`compose`), `scout/source.py` and `scout/slot.py`.
The production CI workflow tests the shared rules and website consumer on
pushes that touch the feed.

Feed level:
- Exactly the six top-level keys above — no more, no fewer.
  `feed_version` must be exactly `"scout-feed-v1"`.
- **`items` must contain between 1 and 5 items — never more than 5.**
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
  must fall within 30 minutes of the actual sweep completion time.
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
  requires at least one source per new finding to be a working public
  HTTPS URL (resolves publicly, returns 200). No fabricated URLs,
  quotes, prices, or dates.
- An item whose ID or content already appears in the current feed is
  not republished with a new timestamp.
- A single run contributes at most 5 new findings; the published list
  is newest-first and capped at 5 total.

A completed quiet sweep retains the exact items, sets
`last_check_status` to `no_new_findings`, and advances `generated_at`,
`as_of_et`, and `last_checked_at` using the actual completion time.
Source validation applies to each finding. After all its source alternatives
fail, skip that finding and publish the validated findings with the exact-slot
receipt. The receipt records skipped item IDs and source failures. If every new
finding is skipped, a completed sweep publishes the quiet update described
above. Reconsider a skipped finding in a later sweep when a credible, reachable
source is available.

An incomplete sweep or an unexpected failure in preparation leaves the public
feed untouched. The public timestamp shows freshness. The exact-slot receipt
establishes coverage. An owner-authorized after-hours publication uses
a manual receipt and the same source validation and feed contract. See
the [manual entry point](RUNNER.md#manual-after-hours-entry-point).
