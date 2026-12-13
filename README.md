# Market-Intell-Scout-Feed

The [live Tactical Scout panel](https://marketinteloutlook.com/#tactical-scout)
fetches `scout-latest.json` when the page loads and refreshes it every
15 minutes. No website rebuild is needed for Scout feed changes.

- [RUNNER.md](RUNNER.md) is the operating procedure for the scheduler,
  hosted preparation, publication, and recovery.
- [SCOUT-RUNBOOK.md](SCOUT-RUNBOOK.md) defines the research policy and
  public feed contract.
- `scout-latest.json` is the public feed. `.scout/receipts/` contains
  the exact-slot publication receipts.
