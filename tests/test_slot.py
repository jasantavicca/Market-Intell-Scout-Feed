import datetime as dt
import unittest
from unittest.mock import patch, MagicMock

from test_runner import CLOCK, FEED, ITEM, result
import slot
import source

BASE = 'a' * 40
REVISION = 'b' * 40
COMMIT = 'c' * 40
ENDED = CLOCK + dt.timedelta(minutes=4)
CURRENT = dict(FEED, items=[dict(ITEM, observed_at='2026-11-08T09:30:00-05:00')], last_checked_at='2026-11-08T09:35:00-05:00')
PATH = slot.receipt_path(CLOCK)


def sweep(items=()):
    return {**result(list(items)), 'slot': CLOCK.isoformat(), 'operator': 'chatgpt',
            'started_at': CLOCK.isoformat(), 'completed_at': ENDED.isoformat(), 'incident': None}


class SlotTests(unittest.TestCase):
    def test_real_detroit_schedule(self):
        for month, offset in ((7, -4), (11, -5)):
            for hour in range(7, 21):
                stamp = CLOCK.replace(month=month, hour=hour)
                self.assertEqual(slot.parse_slot(stamp.isoformat()), stamp)
                self.assertEqual(stamp.utcoffset().total_seconds() / 3600, offset)
        for hour, minute in ((6, 30), (7, 29), (21, 30)):
            with self.assertRaises(ValueError):
                slot.parse_slot(CLOCK.replace(hour=hour, minute=minute).isoformat())

    def test_manual_after_hours_candidate_has_a_distinct_receipt(self):
        start = CLOCK.replace(hour=23, minute=5)
        end = start + dt.timedelta(minutes=8)
        data = dict(sweep(), manual=True, slot=start.isoformat(), started_at=start.isoformat(),
                    completed_at=end.isoformat())
        path = slot.receipt_path(start)
        files = slot.prepare(CURRENT, data, BASE, REVISION, end, 'attempt')
        self.assertEqual(set(files), {slot.FEED, path})
        self.assertEqual(files[path]['outcome'], 'manual')
        self.assertEqual(files[path]['feed_blob_sha'], slot.blob_sha(files[slot.FEED]))
        with self.assertRaises(ValueError):
            slot.parse_slot(start.isoformat())
        with self.assertRaises(ValueError):
            slot.prepare(CURRENT, dict(sweep(), manual=True), BASE, REVISION, ENDED, 'attempt')
        with self.assertRaises(ValueError):
            slot.prepare(CURRENT, dict(data, operator='muse', incident='INC-example'),
                         BASE, REVISION, end, 'attempt')
        before_open = start.replace(hour=7, minute=29)
        opening = before_open + dt.timedelta(minutes=1)
        with self.assertRaises(ValueError):
            slot.prepare(CURRENT, dict(data, slot=before_open.isoformat(),
                         started_at=before_open.isoformat(), completed_at=opening.isoformat()),
                         BASE, REVISION, opening, 'attempt')

    def test_quiet_candidate_keeps_items_and_has_both_completion_timestamps(self):
        files = slot.prepare(CURRENT, sweep(), BASE, REVISION, ENDED, 'attempt')
        feed = files[slot.FEED]
        self.assertEqual(feed['items'], CURRENT['items'])
        self.assertEqual(feed['generated_at'], ENDED.isoformat())
        self.assertEqual(feed['last_checked_at'], ENDED.isoformat())
        self.assertEqual(files[PATH]['feed_blob_sha'], slot.blob_sha(feed))
        self.assertEqual(slot.verify_readback(files, files, slot.blob_sha(feed), COMMIT)['readback'], 'verified')
        with self.assertRaises(slot.VerificationFailed):
            slot.verify_readback(files, files, BASE, COMMIT)
        with self.assertRaises(slot.VerificationFailed):
            slot.verify_readback(files, {**files, PATH: {}}, slot.blob_sha(feed), COMMIT)

    def test_unreachable_finding_is_skipped_with_receipt(self):
        bad = dict(ITEM, id='scout-20261108-1030-blocked', title='Blocked finding',
                   sources=[{'title': 'Blocked', 'url': 'https://blocked.example/news'}])
        good = dict(ITEM, id='scout-20261108-1030-valid', title='Valid finding',
                    sources=[{'title': 'Valid', 'url': 'https://valid.example/news'}])

        def check(url):
            if url == bad['sources'][0]['url']:
                raise OSError('Source HTTP 403')
            return {'final_url': url, 'http_status': 200}

        for items, published in (([bad, good], [good]), ([bad], [])):
            with self.subTest(published=bool(published)), patch.object(source, 'verify', side_effect=check):
                files = slot.prepare(CURRENT, sweep(items), BASE, REVISION, ENDED, 'attempt')
                feed, receipt = files[slot.FEED], files[PATH]
                self.assertEqual(feed['items'], published + CURRENT['items'])
                self.assertEqual(feed['last_check_status'],
                                 'new_findings' if published else 'no_new_findings')
                self.assertEqual(feed['last_checked_at'], ENDED.isoformat())
                self.assertEqual(receipt['source_skips'], [{
                    'item_id': bad['id'], 'prior_failures': ['OSError: Source HTTP 403']}])
                self.assertEqual([entry['item_id'] for entry in receipt['source_checks']],
                                 [item['id'] for item in published])
                self.assertEqual(receipt['feed_blob_sha'], slot.blob_sha(feed))
                self.assertEqual(slot.verify_readback(files, files, slot.blob_sha(feed), COMMIT)
                                 ['readback'], 'verified')

    def test_unexpected_validation_failure_or_incomplete_research_blocks_publication(self):
        fresh = dict(ITEM, id='scout-20261108-1030-new', title='New material event')
        with patch.object(slot, 'verify_findings', side_effect=ValueError('source failed')):
            with self.assertRaisesRegex(ValueError, 'source failed'):
                slot.prepare(CURRENT, sweep([fresh]), BASE, REVISION, ENDED, 'attempt')
        with self.assertRaisesRegex(ValueError, 'Incomplete research'):
            slot.prepare(CURRENT, dict(sweep(), coverage={}), BASE, REVISION, ENDED, 'attempt')

    def test_muse_requires_grace_and_incident(self):
        data = dict(sweep(), operator='muse', incident='INC-example')
        with self.assertRaisesRegex(ValueError, 'grace'):
            slot.prepare(CURRENT, data, BASE, REVISION, ENDED, 'attempt')
        late = CLOCK + slot.GRACE
        data.update(started_at=late.isoformat(), completed_at=late.isoformat())
        receipt = slot.prepare(CURRENT, data, BASE, REVISION, late, 'attempt')[PATH]
        self.assertEqual(receipt['outcome'], 'late')
        self.assertEqual(receipt['incident'], 'INC-example')

    def test_concurrent_writer_stands_down_on_exact_receipt(self):
        gh = MagicMock()
        gh.head.side_effect = [BASE, COMMIT]
        gh.read.side_effect = [None, CURRENT, {'slot': CLOCK.isoformat()}]
        gh.write_slot.side_effect = slot.HeadChanged()
        gh.inspect.return_value = {'commit_sha': COMMIT, 'readback': 'verified'}
        with patch.object(slot.time, 'sleep'):
            self.assertEqual(slot.publish(gh, sweep(), REVISION, lambda: ENDED)['commit_sha'], COMMIT)
        gh.write_slot.assert_called_once()
        gh.inspect.assert_called_once_with(PATH)

    def test_monitor_distinguishes_freshness_recovery_and_all_stop(self):
        gh = MagicMock()
        gh.read.side_effect = [CURRENT, None] * 3
        self.assertEqual(slot.monitor(gh, CLOCK, ENDED)['action'], 'wait')
        self.assertEqual(slot.monitor(gh, CLOCK, CLOCK + slot.GRACE)['action'], 'recover')
        self.assertEqual(slot.monitor(gh, CLOCK, CLOCK + slot.GRACE, True)['action'], 'alarm')
        gh.read.side_effect = [dict(CURRENT, last_checked_at=ENDED.isoformat()), {'slot': CLOCK.isoformat()}]
        gh.inspect.return_value = {'operator': 'muse'}
        recovered = slot.monitor(gh, CLOCK, CLOCK + slot.GRACE)
        self.assertEqual(recovered['action'], 'stand_down')
        self.assertTrue(recovered['feed_fresh_for_slot'])
        self.assertFalse(recovered['primary_verified'])


    def test_lost_ref_response_and_readback_retry(self):
        files = slot.prepare(CURRENT, sweep(), BASE, REVISION, ENDED, 'attempt')
        gh = object.__new__(slot.Publisher)
        gh.branch = 'scout-v1-test-fixture'
        gh.head = MagicMock(side_effect=[BASE, COMMIT, COMMIT, COMMIT])
        gh.call = MagicMock(side_effect=[{'tree': {'sha': 'tree'}}, {'sha': 'new-tree'},
                                       {'sha': COMMIT}, TimeoutError()])
        gh.read = MagicMock(side_effect=[TimeoutError(), files[PATH], files[slot.FEED], files[PATH]])
        gh.feed_object = MagicMock(return_value={'sha': files[PATH]['feed_blob_sha']})
        with patch.object(slot.time, 'sleep'):
            self.assertEqual(gh.write_slot(BASE, files)['commit_sha'], COMMIT)
        self.assertEqual(gh.call.call_args.args[1], {'sha': COMMIT, 'force': False})


class SourceTests(unittest.TestCase):
    def test_first_resolver_failure_recovers_via_alternate(self):
        ipv4 = (200, '', b'{"Status":0,"Answer":[{"type":1,"data":"1.1.1.1"}]}')
        ipv6 = (200, '', b'{"Status":0,"Answer":[]}')
        with patch.object(source, 'request', side_effect=[TimeoutError(), ipv4, ipv6]) as fetch:
            source.resolve_public('example.com')
        self.assertTrue(fetch.call_args.args[0].startswith(source.RESOLVERS[1]))

    def test_tries_alternate_source_and_rejects_private_direct_address(self):
        item = dict(ITEM, sources=[{'url': 'https://bad.example'}, {'url': 'https://good.example'}])
        with patch.object(source, 'verify', side_effect=[OSError('HTTP 403'),
                          {'final_url': 'https://good.example', 'http_status': 200}]):
            checks, skips = source.verify_findings([item])
            evidence, = checks
            self.assertEqual(skips, [])
        self.assertEqual(evidence['url'], 'https://good.example')
        self.assertEqual(len(evidence['prior_failures']), 1)
        with self.assertRaises(ValueError):
            source.verify('https://127.0.0.1/')
