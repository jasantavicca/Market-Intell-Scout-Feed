# Tactical Scout v1.0 operations

Updated December 20, 2026.

Use this procedure for scheduled publication, manual recovery, and
independent verification. Follow [SCOUT-RUNBOOK.md](SCOUT-RUNBOOK.md)
for market-research scope, evidence, alerts, and the public feed contract.

## Scheduled entry point

ChatGPT is the sole scheduled primary. Slots are daily at :30 from 07:30
through 20:30 America/Detroit, including weekends. Muse independently
monitors exact slots and may recover an eligible slot after the 20-minute
grace period. GitHub Actions prepares and validates submitted research.
The old scheduled GitHub research runner, repository watchdog, and
`.scout/heartbeat.json` are retired.

Use the exact scheduled occurrence when provided. If the scheduler wakes
early, wait until that slot opens before starting the sweep or recording
`started_at`. When the scheduled occurrence is unavailable, use the next
eligible slot if its start is within five minutes, otherwise use the
currently active eligible slot. Stand down if there is no eligible slot.
Use actual Detroit-offset times throughout. A slot ends one hour after
it starts. Prepare its sweep before that deadline.

## Manual after-hours entry point

When the owner explicitly requests immediate publication outside the
scheduled window, ChatGPT may run a manual sweep. Use the start of the
actual Detroit minute when research began as the slot and add
`"manual": true` to the sweep. The supported window is 9:30 PM through
7:29 AM ET. Complete research before the next scheduled window opens and
prepare it within one hour of its start. Use the same hosted preparation,
atomic publication, source checks, and readback as a scheduled run.

A manual receipt uses the actual date and minute and has outcome
`manual`. Use `slot.py inspect <slot> --manual` to verify it. Scheduled
monitoring, recovery, and counts continue to use the scheduled slots.

## Publication flow

1. **Connect and reconcile.** Use the authenticated GitHub connector for
   `jasantavicca/Market-Intell-Scout-Feed`. Read the `main` commit SHA,
   the feed at that commit, its blob SHA, and the exact receipt path
   `.scout/receipts/YYYY-MM-DD/HHMM.json`. Verify any existing receipt
   with the feed at its publication commit, then stand down. If the
   public check time covers the slot and the receipt is missing, reconcile
   before publishing. This route uses the connector's authentication for
   GitHub operations and a GitHub-hosted job for source networking.
   A local publisher token or local public DNS is unnecessary.
2. **Complete the research.** Apply the governance above and record a
   sweep with keys `slot`, `operator`, `started_at`, `completed_at`,
   `incident`, `coverage`, and `items`. Use `chatgpt` and a null
   incident for the primary. Muse uses `muse` and an `INC-…` incident.
   The coverage object maps `semiconductors_ai`, `software_networking`,
   `power_grid`, `healthcare`, `international`, `oil_shipping`, and
   `macro_markets` to factual descriptions of the completed checks.
3. **Submit for hosted preparation.** Use the connector to update
   `.scout/remote-request.json` on `scout-v1-test-remote-validation`
   with `{"base":"<full main commit SHA>","sweep":{...}}`. Use the current
   request blob SHA for the update and retain the resulting request
   commit SHA. A push to that path starts
   [Scout remote preparation](https://github.com/jasantavicca/Market-Intell-Scout-Feed/blob/scout-v1-test-remote-validation/.github/workflows/scout-remote-prepare.yml).
   The job reads the submitted payload at the triggering commit and
   the feed at its declared base. It runs the shared `scout/slot.py prepare`
   at the immutable revision pinned in the workflow. The source gate checks
   public DNS and HTTPS 200 and tries alternative links per finding. Follow
   the [source validation policy](SCOUT-RUNBOOK.md)
   for skipped findings. Discovery excerpts cannot satisfy the source gate.
4. **Verify the prepared candidate.** Find the push run by the exact
   request commit SHA and require a successful preparation job with
   `scout-prepared/intended.json` (the `intended.json` file in the
   `scout-prepared` artifact). The job logs also emit that exact JSON
   when artifact retrieval is unavailable. Require the intended
   `scout-latest.json` and only the exact-slot receipt, matching the
   submitted slot and base. Match the receipt's validation revision to the
   workflow pin at the triggering request commit and check the canonical feed
   blob hash. Use the prepared bytes for each
   file with the shared serializer, including the final newline.
5. **Publish atomically.** Recheck the live head and exact receipt
   immediately before writing. Create a Git tree based on the captured
   production head's tree with only the two prepared file changes.
   Create one commit with that head as its sole parent. Verify the
   staged diff contains exactly the feed and receipt. Update `main`
   through the connector with `expected_sha` equal to the captured
   parent and `force=false`. A new head requires reconciliation and
   fresh preparation against the new base, using the original research
   timestamps and rechecking the sweep against the new feed.
6. **Verify GitHub and the website.** Fetch both files at the production
   commit and confirm the exact receipt is present on `main`. Compare
   both files byte for byte and confirm their Git blob SHAs. Use
   `python3 scout/slot.py verify intended.json readback.json --commit <commit-sha> --file-sha <feed-blob-sha>`
   at the pinned revision, where the readback maps the two paths to the
   GitHub objects. Verify the production CI result for that commit.
   Open the [live Tactical Scout panel](https://marketinteloutlook.com/#tactical-scout)
   read-only in a browser and check that the rendered timestamp, status,
   and findings match that publication. Record GitHub readback and site
   visibility separately. When the site shows a later feed, report which
   slot was visible and whether the intended publication could be verified
   on the site.

The December 13 11:30 AM ET recovery exercised this route. Hosted
preparation accepted an alternate source after the first returned HTTP
403. The conditional write, exact readback, production CI, and rendered
panel were verified. [Preparation run](https://github.com/jasantavicca/Market-Intell-Scout-Feed/actions/runs/49137395075)
· [Production commit](https://github.com/jasantavicca/Market-Intell-Scout-Feed/commit/661523c51390423961622fe231c9184f47c3a5c7)

## Recovery and alerts

Use `python3 scout/slot.py monitor <slot>` to distinguish exact-slot
verification from public feed freshness. Muse acts on `recover` through
the publication flow above. A verified receipt closes the slot.
`python3 scout/slot.py inspect <slot>` reconstructs the publication commit
from receipt history and verifies its feed and blob SHA.

Use at most three attempts for transient source or GitHub failures.
After a conflict or uncertain write, reconcile the current head and
receipt before retrying. Preserve the original research timestamps.
Never force a branch update, use a feed-only fallback, or synthesize a
heartbeat for incomplete research. A missing historical receipt stays
unverified. An already-verified commit stands even if the website
visibility check fails. Continue with read-only website verification
without rewriting the feed.

Record recovered errors with the exact slot and relevant attempt, run,
or commit. Successful quiet checks need no alert. When primary and
authorized recovery are exhausted, use `monitor --recovery-exhausted`
and its per-slot alarm key to deduplicate owner alerts. Report the
failed stage, observed error, last verified feed time, and unresolved
status. Keep independent site observations in the same monitoring record.
Muse recoveries count separately from primary success. Track the
coordinated cutover through 98 slots over seven consecutive days.
