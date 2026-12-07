const assert = require('node:assert/strict');
const fs = require('node:fs');
const cp = require('node:child_process');
const valid = require('./site-validator.cjs');
const feed = JSON.parse(fs.readFileSync('scout-latest.json', 'utf8'));
assert.equal(valid(feed), true);
const bad = structuredClone(feed);
bad.items.find(x => x.id.includes('eprx')).evidence_grade = 'single_source';
assert.equal(valid(bad), false, 'Original Eupraxia typo must reproduce whole-feed failure');
const normalized = cp.execFileSync('python3', ['-c',
  'import sys,json;sys.path.insert(0,"scout");from schema import serialize_feed;print(serialize_feed(json.load(sys.stdin)))'],
  {input: JSON.stringify(bad), encoding:'utf8'});
assert.equal(valid(JSON.parse(normalized)), true, 'Serialized candidate must pass the actual website validator');
console.log('PASS: current feed, original whole-feed rejection, normalized feed accepted by captured live validator');
