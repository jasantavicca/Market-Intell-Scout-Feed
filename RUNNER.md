# Tactical Scout v1.0 operations

ChatGPT is the sole scheduled primary, daily at :30 from 07:30 through
20:30 America/Detroit. Muse monitors the exact slot and may recover it after
the 20-minute grace window. No GitHub Actions job runs production research.
CI still validates proposed and published feed data. The old
`.scout/heartbeat.json` is historical.

Keep the research-to-publication chain as short as practical. Retained
dependencies need bounded failure handling and automatic recovery. Record
recovered failures. Alarm the owner only when publication is still unverified
after the primary and authorized recovery paths are exhausted.

## Operator contract

1. Obtain the exact slot receipt path `.scout/receipts/YYYY-MM-DD/HHMM.json`,
   branch head and feed before research. A verified receipt closes the slot.
   A current public timestamp with a missing receipt calls for reconciliation.
2. Collect the existing seven-group research output. Add `slot`, `operator`
   (`chatgpt` or `muse`), the actual Detroit offset timestamps `started_at`
   and `completed_at`, and `incident` (null for primary, `INC-…` for recovery).
   Submit within the slot. Preserve the original research timestamps on retry.
3. Invoke `python3 scout/slot.py publish sweep.json --revision <code-sha>`
   with a repository-scoped credential, or use the connector route below.
   The publisher validates the base, composes the feed, validates public DNS
   and HTTPS 200 for a source on each new item, and serializes strictly.
   It tests alternate resolvers and source links on failure. It advances the
   branch without force and verifies the exact feed and receipt at the
   resulting commit. A quiet sweep preserves the items and advances both
   completion timestamps.
4. For a connector runtime, use `slot.py prepare` with the exact current
   feed and head. Verify any exact-slot receipt before calling prepare. Create
   one tree containing only the returned feed and receipt, with one parent at
   the captured head. Advance the branch with the expected SHA and no force.
   Fetch the receipt from the branch plus both files from the publication
   commit. Run `slot.py verify` against those files, the commit SHA, and
   GitHub's returned feed blob SHA. On conflict refetch and reconcile the
   exact slot before retrying. After an ambiguous write, inspect the
   already-committed receipt before creating a new commit. Cap retries at
   three. Do not perform a feed-only write as a fallback.
5. The immutable receipt in the publication commit stores the feed blob SHA.
   The containing commit supplies the receipt's commit SHA, which cannot be
   embedded in that commit. `slot.py inspect <slot>` reconstructs that link
   and verifies the receipt against the strict feed readback. Record
   browser-rendered site visibility against this exact commit separately
   from publishing. A site mismatch does not erase a verified write.

## Independent monitoring

`python3 scout/slot.py monitor <slot>` reports primary verification and public
feed freshness separately and returns the next action. Muse should act on
`recover` using the same publisher, recheck immediately before moving the
branch, and record the incident ID. During recovery, retry bounded transient
source and GitHub errors. When retries are exhausted, recheck with
`--recovery-exhausted`. Use the returned per-slot alarm key to deduplicate
delivery. A recoverable failure and a successful Muse recovery belong in the
incident record. Preserve exact receipt results, site observations, and incident
outcomes in the monitoring record. Historical slots without evidence are
unknown. A repair or absorbed interval cannot count as a primary success.

The monitor and publisher are called by the external operators. There is no
new scheduler. For cutover, prove both operators can run the same validated
route, then switch their instructions together with merging this change.
Keep the prior configuration ready for rollback without enabling two primaries.
Verify the live site's rendered panel, and track 98 slots over seven consecutive
days. Muse recoveries count separately and leave a primary miss.
