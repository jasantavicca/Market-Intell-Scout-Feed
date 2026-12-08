const assert = require('node:assert/strict');
const fs = require('node:fs');
const cp = require('node:child_process');
const valid = require('./site-validator.cjs');
const feed = JSON.parse(fs.readFileSync('scout-latest.json', 'utf8'));
assert.equal(valid(feed), true);
// Fixed historical fixture: independent of the rotating production feed.
const fixture = {
  "feed_version": "scout-feed-v1",
  "generated_at": "2026-12-07T07:34:04-05:00",
  "as_of_et": "12/7/2026, 7:34 AM ET",
  "items": [
    {
      "id": "scout-20261207-0730-eprx",
      "observed_at": "2026-12-07T07:34:04-05:00",
      "title": "Eupraxia reports positive interim Phase 2b results; post-release price unverified",
      "summary": "At 6:30 AM ET the company reported its 120 mg dose met the primary histology endpoint at week 24 in the interim RESOLVE analysis. Symptom response was 65% versus 39% on placebo; no treatment-related serious adverse events reported. RTTNews reported shares +15.31% to $7.23 overnight before the result, not a post-release move. Clinical results are company-reported only at this point. Interim sample included 73 patients at week 24 and 16 at week 52; larger final data and FDA feedback remain necessary. Management previously projected runway into H2 2028.",
      "tickers": [
        "EPRX"
      ],
      "sectors": [
        "Healthcare",
        "Biotech"
      ],
      "evidence_grade": "single-source",
      "observations": [
        {
          "label": "Company release",
          "value": "6:30 AM ET; primary endpoint met in 120 mg group"
        },
        {
          "label": "Prior overnight quote",
          "value": "$7.23 (+15.31%) reported at 1:33 AM ET, before release"
        },
        {
          "label": "Next indicators",
          "value": "8 AM ET webcast, final Phase 2b data, FDA meeting and post-release price"
        }
      ],
      "key_finding": "Positive randomized interim results are a material development, not yet independent clinical validation or approval.",
      "sources": [
        {
          "title": "Company interim results",
          "url": "https://www.globenewswire.com/fr/news-release/2026/12/07/3416141/0/en/eupraxia-pharmaceuticals-achieves-statistical-significance-in-the-primary-endpoint-and-in-multiple-secondary-endpoints-on-interim-analysis-of-its-resolve-2b-trial.html"
        },
        {
          "title": "RTTNews pre-release quote",
          "url": "https://www.rttnews.com/3720791/eupraxia-eprx-to-report-phase-2b-esophageal-disease-trial-results-monday-shares-up-15-overnight.aspx"
        },
        {
          "title": "Company financial results",
          "url": "https://www.globenewswire.com/news-release/2026/11/10/3400184/0/en/eupraxia-pharmaceuticals-reports-third-quarter-2026-financial-results.html"
        }
      ],
      "status": "new",
      "supersedes": null
    }
  ],
  "last_checked_at": "2026-12-07T07:34:04-05:00",
  "last_check_status": "new_findings"
};
assert.equal(valid(fixture), true, 'Historical fixture must be valid before mutation');
const bad = structuredClone(fixture);
bad.items[0].evidence_grade = 'single_source';
assert.equal(valid(bad), false, 'Original Eupraxia typo must reproduce whole-feed failure');
const normalized = cp.execFileSync('python3', ['-c',
  'import sys,json;sys.path.insert(0,"scout");from schema import serialize_feed;print(serialize_feed(json.load(sys.stdin)))'],
  {input: JSON.stringify(bad), encoding:'utf8'});
assert.equal(valid(JSON.parse(normalized)), true, 'Serialized candidate must pass the actual website validator');
console.log('PASS: current feed, original whole-feed rejection, normalized feed accepted by captured live validator');
