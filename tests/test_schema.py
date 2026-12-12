import copy
import json
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch
import runner as r
from schema import validate_feed, serialize_feed
from test_runner import ITEM, FEED, CLOCK, result


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.feed = dict(copy.deepcopy(FEED), items=[copy.deepcopy(ITEM)])

    def test_original_eupraxia_failure_and_recognized_variants(self):
        for grade in ('single_source', ' Single Source ', 'SINGLE-SOURCE', 'single-source'):
            feed = copy.deepcopy(self.feed)
            feed['items'][0]['evidence_grade'] = grade
            self.assertEqual(json.loads(serialize_feed(feed))['items'][0]['evidence_grade'], 'single-source')
            self.assertEqual(feed['items'][0]['evidence_grade'], grade)
        bad = copy.deepcopy(self.feed)
        bad['items'][0]['evidence_grade'] = 'single_source'
        with self.assertRaises(ValueError):
            validate_feed(bad)

    def test_invalid_fields_sources_and_timestamps(self):
        mutations = [lambda f: f.update(feed_version='v2'), lambda f: f.update(as_of_et=' '),
            lambda f: f.update(extra=1), lambda f: f.update(items=[]),
            lambda f: f.update(generated_at='2026-02-30T10:00:00-05:00'),
            lambda f: f.update(last_checked_at='2026-11-08T10:30:00'),
            lambda f: f.update(last_check_status='success'),
            lambda f: f['items'][0].update(title=' '),
            lambda f: f['items'][0].update(summary=None),
            lambda f: f['items'][0].update(id=12),
            lambda f: f['items'][0].update(observed_at='yesterday'),
            lambda f: f['items'][0].update(evidence_grade='guess'),
            lambda f: f['items'][0].update(tickers='TEST'),
            lambda f: f['items'][0].update(status='unknown'),
            lambda f: f['items'][0].update(sources=[]),
            lambda f: f['items'][0].update(sources=[None]),
            lambda f: f['items'][0]['sources'][0].update(title=''),
            lambda f: f['items'][0]['sources'][0].update(url='javascript:alert(1)'),
            lambda f: f['items'][0]['sources'][0].update(url='https://'),
            lambda f: f['items'][0]['sources'][0].update(url='https://example.com:bad'),
            lambda f: f['items'].append(copy.deepcopy(f['items'][0]))]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                feed = copy.deepcopy(self.feed)
                mutation(feed)
                with self.assertRaises(ValueError):
                    serialize_feed(feed)

    def test_retained_items_checked_before_any_git_call(self):
        gh = object.__new__(r.GitHub)
        gh.call = MagicMock()
        feed = copy.deepcopy(self.feed)
        feed['items'].append(dict(ITEM, id='scout-20261108-1030-bad', evidence_grade='guess'))
        original = copy.deepcopy(feed)
        with self.assertRaises(ValueError):
            gh.publish('old', {r.FEED: feed, r.STATE: {'completed_slot': 'new'}})
        gh.call.assert_not_called()
        self.assertEqual(feed, original)

    def test_readback_uses_same_strict_gate(self):
        gh = object.__new__(r.GitHub)
        gh.call = lambda *a, **kw: {'sha': 'new', 'tree': {'sha': 'base'}}
        bad = copy.deepcopy(self.feed)
        bad['items'][0]['evidence_grade'] = 'single_source'
        gh.read = lambda path: bad
        with self.assertRaises(ValueError):
            gh.publish('old', {r.FEED: self.feed})

    def test_normal_quiet_run_reaches_real_publication_gate(self):
        gh = object.__new__(r.GitHub)
        writes = []
        def call(path, payload=None, method=None):
            if path == '/git/trees':
                writes.extend(payload['tree'])
            return {'sha': 'new', 'tree': {'sha': 'base'}}
        gh.call = call
        checked = r.checked_feed(self.feed, None, CLOCK)
        gh.read = lambda path: checked if path == r.FEED else {'completed_slot': CLOCK.isoformat()}
        gh.publish('old', {r.FEED: checked, r.STATE: {'completed_slot': CLOCK.isoformat()}})
        published = json.loads(next(x['content'] for x in writes if x['path'] == r.FEED))
        validate_feed(published)
        self.assertEqual(published['items'], self.feed['items'])
        self.assertEqual(published['generated_at'], CLOCK.isoformat(timespec='seconds'))
        self.assertEqual(published['last_check_status'], 'no_new_findings')

    def test_current_production_feed(self):
        validate_feed(json.loads((Path(__file__).resolve().parents[1] / 'scout-latest.json').read_text()))

    def test_scheduled_main_gates_quiet_and_invalid_runs(self):
        for invalid in (False, True):
            gh = object.__new__(r.GitHub)
            writes = []
            state = {}
            live = copy.deepcopy(self.feed)
            def call(path, payload=None, method=None):
                if path == '/git/trees':
                    writes.extend(payload['tree'])
                return {'sha': 'new', 'tree': {'sha': 'base'}}
            def read(path, ref='main', optional=False):
                match = next((x for x in reversed(writes) if x['path'] == path), None)
                return json.loads(match['content']) if match else copy.deepcopy(live if path == r.FEED else state)
            gh.call, gh.read, gh.head = call, read, lambda: 'head'
            findings = result([dict(ITEM, evidence_grade='guess')]) if invalid else result([])
            with patch.object(r, 'GitHub', return_value=gh), patch.object(r, 'now', return_value=CLOCK), patch.object(r, 'research', return_value=(findings, {})), patch.object(r, 'recover'), patch.object(r, 'alert'), patch.dict(r.os.environ, {'SCOUT_MODE': 'research', 'HEALTHCHECK_URL': ''}):
                if invalid:
                    with self.assertRaises(ValueError):
                        r.main()
                    self.assertEqual({x['path'] for x in writes}, {r.STATE})
                    self.assertNotIn('last_success_at', read(r.STATE))
                    self.assertNotIn('completed_slot', read(r.STATE))
                    self.assertEqual(read(r.FEED), live)
                else:
                    r.main()
                    self.assertEqual({x['path'] for x in writes}, {r.FEED, r.STATE})
                    validate_feed(read(r.FEED))

    def test_compose_normalizes_before_research_validation(self):
        candidate = dict(ITEM, evidence_grade='single_source')
        composed = r.compose(dict(FEED, items=[]), result([candidate]), CLOCK, False)
        self.assertEqual(composed['items'][0]['evidence_grade'], 'single-source')
        self.assertEqual(candidate['evidence_grade'], 'single_source')
