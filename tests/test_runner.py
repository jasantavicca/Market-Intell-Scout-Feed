import copy
import datetime as dt
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, MagicMock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scout'))
import runner as r
import test_run

CLOCK = dt.datetime(2026, 11, 8, 10, 30, tzinfo=r.ET)
ITEM = {'id': 'scout-20261108-1030-example', 'observed_at': CLOCK.isoformat(),
        'title': 'Example fixture', 'summary': 'A material event happened. Its impact remains uncertain.',
        'tickers': ['TEST'], 'sectors': ['Energy'], 'evidence_grade': 'single-source',
        'observations': [{'label': 'Risk', 'value': 'Uncertain impact'}],
        'key_finding': 'An example', 'sources': [{'title': 'Dated source', 'url': 'https://example.com/'}],
        'status': 'new', 'supersedes': None}
FEED = {'feed_version': 'scout-feed-v1', 'generated_at': '2026-11-08T09:30:00-05:00',
        'as_of_et': '9:30 AM EST', 'items': [],
        'last_checked_at': CLOCK.isoformat(), 'last_check_status': 'no_new_findings'}
def result(items):
    return {'coverage': {k: 'Checked dated public sources for this sector.' for k in
            ('semiconductors_ai', 'software_networking', 'power_grid', 'healthcare',
             'international', 'oil_shipping', 'macro_markets')}, 'items': items}

class RunnerTests(unittest.TestCase):
    def test_detroit_schedule_dst_weekends_boundaries(self):
        for month, offset in [(7, -4), (11, -5)]:
            for hour in range(9, 17):
                clock = CLOCK.replace(month=month, hour=hour)
                self.assertEqual(r.slot_at(clock).hour, hour)
                self.assertEqual(clock.utcoffset().total_seconds(), offset * 3600)
        self.assertIsNone(r.slot_at(CLOCK.replace(hour=9, minute=29)))
        self.assertEqual(r.slot_at(CLOCK.replace(hour=17, minute=29)).hour, 16)
        self.assertIsNone(r.slot_at(CLOCK.replace(hour=17, minute=30)))

    def test_manual_trial_does_not_publish_and_researches_once(self):
        gh = MagicMock()
        gh.head.return_value = 'head'
        gh.read.return_value = FEED
        with patch.object(r, 'GitHub', return_value=gh), \
             patch.object(r, 'research', return_value=(result([]), {})) as research, \
             patch.object(test_run.Path, 'write_text'), patch.dict(r.os.environ):
            test_run.main()
        research.assert_called_once()
        gh.publish.assert_not_called()
        gh.call.assert_not_called()
        self.assertEqual(gh.read.call_count, 2)

    def test_no_change_preserves_timestamp_and_input(self):
        current = copy.deepcopy(FEED)
        self.assertIsNone(r.compose(current, result([]), CLOCK))
        self.assertEqual(current, FEED)

    def test_success_check_preserves_findings_and_updates_watchdog_metadata(self):
        current = dict(FEED, items=[ITEM])
        original = copy.deepcopy(current)
        checked = r.checked_feed(current, None, CLOCK)
        self.assertEqual(current, original)
        self.assertEqual(checked['items'], original['items'])
        self.assertEqual(checked['generated_at'], CLOCK.isoformat(timespec='seconds'))
        self.assertEqual(checked['as_of_et'], 'November 08, 2026 at 10:30 AM EST')
        self.assertEqual(checked['last_checked_at'], CLOCK.isoformat(timespec='seconds'))
        self.assertEqual(checked['last_check_status'], 'no_new_findings')

    def test_new_findings_use_actual_completion_time(self):
        updated = r.compose(FEED, result([ITEM]), CLOCK, False)
        completed = CLOCK + dt.timedelta(minutes=4)
        checked = r.checked_feed(FEED, updated, completed)
        self.assertEqual(checked['generated_at'], completed.isoformat(timespec='seconds'))
        self.assertEqual(checked['last_checked_at'], completed.isoformat(timespec='seconds'))
        self.assertEqual(checked['last_check_status'], 'new_findings')

    def test_empty_or_partial_research_is_failure(self):
        for bad in ({}, {'items': []}, {'coverage': {}, 'items': []}):
            with self.assertRaises(ValueError):
                r.compose(FEED, bad, CLOCK)

    def test_new_findings_keep_previous_items_and_max_five(self):
        current = copy.deepcopy(FEED)
        current['items'] = [dict(ITEM, id='scout-20261108-0930-old-' + str(i)) for i in range(5)]
        item = dict(ITEM, title='New material announcement')
        updated = r.compose(current, result([item]), CLOCK, False)
        self.assertEqual(len(updated['items']), 5)
        self.assertEqual(updated['items'][0], item)
        self.assertEqual(updated['items'][1], current['items'][0])

    def test_duplicate_ignores_new_id_and_clock(self):
        current = dict(FEED, items=[ITEM])
        self.assertIsNone(r.compose(current, result([dict(ITEM, id='scout-20261108-1031-new-id')]), CLOCK, False))

    def test_corrections_reference_prior_id(self):
        with self.assertRaises(ValueError):
            r.compose(FEED, result([dict(ITEM, status='invalidated')]), CLOCK, False)
        current = dict(FEED, items=[ITEM])
        corrected = dict(ITEM, id='scout-20261108-1030-correction', status='invalidated',
                         supersedes=ITEM['id'], summary='Correction. The earlier claim was wrong.')
        self.assertEqual(r.compose(current, result([corrected]), CLOCK, False)['items'][0], corrected)

    def test_broken_source_rejects_whole_write(self):
        with patch.object(r, 'working_source', return_value=False), self.assertRaises(ValueError):
            r.compose(FEED, result([ITEM]), CLOCK)

    def test_rejects_bad_schema_stale_or_naive_times(self):
        for bad in [dict(ITEM, extra='x'), dict(ITEM, evidence_grade='guess'),
                    dict(ITEM, observed_at='2026-11-08T10:30:00'),
                    dict(ITEM, observed_at='2026-11-07T10:30:00-05:00')]:
            with self.assertRaises(ValueError):
                r.compose(FEED, result([bad]), CLOCK, False)

    def test_success_atomic_commit_and_readback(self):
        gh = object.__new__(r.GitHub)
        calls = []
        def call(path, payload=None, method=None):
            calls.append((path, payload, method))
            if path.startswith('/git/commits/'):
                return {'tree': {'sha': 'base-tree'}}
            return {'sha': 'commit' if path == '/git/commits' else 'tree'}
        gh.call = call
        valid = dict(FEED, items=[ITEM])
        gh.read = lambda path: valid if path == r.FEED else {'outcome': 'published'}
        self.assertEqual(gh.publish('old', {r.FEED: valid, r.STATE: {'outcome': 'published'}}), 'commit')
        self.assertEqual(calls[-1][1], {'sha': 'commit', 'force': False})
        self.assertEqual(calls[1][1]['base_tree'], 'base-tree')
        self.assertEqual(len(calls[1][1]['tree']), 2)

    def test_readback_failure_never_reports_success(self):
        gh = object.__new__(r.GitHub)
        gh.call = lambda *a, **kw: {'sha': 'new', 'tree': {'sha': 'base'}}
        gh.read = lambda path: {}
        with self.assertRaises(ValueError):
            gh.publish('old', {r.FEED: dict(FEED, items=[ITEM])})

    def test_prevents_other_repositories_and_paths(self):
        with patch.dict(r.os.environ, {'GITHUB_REPOSITORY': 'other/repo'}), self.assertRaises(RuntimeError):
            r.GitHub()
        with self.assertRaises(RuntimeError):
            object.__new__(r.GitHub).publish('head', {'index.html': {}})

if __name__ == '__main__':
    unittest.main()

