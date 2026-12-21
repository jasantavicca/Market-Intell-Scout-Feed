"""Plan v1 publisher and receipt contract for the primary and recovery operators."""
import argparse
import datetime as dt
import hashlib
import json
import re
import time
import uuid
from pathlib import Path

from runner import API, ET, FEED, GitHub, checked_feed, compose, now, request
from schema import serialize_feed, timestamp, validate_feed
from source import verify_findings

GRACE = dt.timedelta(minutes=20)
SLOT_LENGTH = dt.timedelta(hours=1)
RECEIPTS = '.scout/receipts/'
HASH = re.compile(r'[0-9a-f]{40}')
BRANCH = re.compile(r'main|scout-v1-test-[a-z0-9-]+')


class HeadChanged(RuntimeError):
    pass


class VerificationFailed(RuntimeError):
    pass


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'


def blob_sha(value):
    raw = encode(value).encode()
    return hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()


def after_hours(moment):
    return not dt.time(7, 30) <= moment.time() < dt.time(21, 30)


def parse_slot(value, *, manual=False):
    slot = timestamp(value, 'slot').astimezone(ET)
    if slot.second or slot.microsecond:
        raise ValueError('Slot must start on a whole minute')
    if manual:
        if not after_hours(slot):
            raise ValueError('Manual publication requires an after-hours slot')
    elif not (7 <= slot.hour <= 20 and slot.minute == 30):
        raise ValueError('Slot is outside the 07:30–20:30 Detroit schedule')
    return slot


def sweep_slot(sweep):
    return parse_slot(sweep['slot'], manual=sweep.get('manual') is True)


def receipt_path(slot):
    return RECEIPTS + slot.strftime('%Y-%m-%d/%H%M.json')


def check_inputs(sweep, slot, clock):
    expected = {'slot', 'operator', 'started_at', 'completed_at', 'coverage', 'items', 'incident'}
    manual = sweep.get('manual') is True
    if manual:
        expected.add('manual')
    if set(sweep) != expected:
        raise ValueError('Sweep keys do not match')
    started = timestamp(sweep['started_at'], 'started_at')
    ended = timestamp(sweep['completed_at'], 'completed_at')
    if not slot <= started <= ended <= clock or clock >= slot + SLOT_LENGTH:
        raise ValueError('Sweep must complete in its active slot using actual Detroit times')
    operator = sweep['operator']
    if manual and (operator != 'chatgpt' or not after_hours(ended)):
        raise ValueError('Manual publication requires a ChatGPT sweep completed after hours')
    if operator == 'muse':
        if started < slot + GRACE or not isinstance(sweep['incident'], str) or not re.fullmatch(
                r'INC-[A-Za-z0-9-]{1,64}', sweep['incident']):
            raise ValueError('Emergency recovery needs an expired grace window and an incident ID')
    elif operator != 'chatgpt' or sweep['incident'] is not None:
        raise ValueError('Invalid primary operator or incident')
    return started, ended


def prepare(current, sweep, base, revision, clock, attempt_id):
    """Compose and validate against the exact base, then check public source liveness."""
    if not HASH.fullmatch(base) or not HASH.fullmatch(revision):
        raise ValueError('Expected full Git SHAs for base and validation revision')
    validate_feed(current)
    slot = sweep_slot(sweep)
    started, ended = check_inputs(sweep, slot, clock)
    research = {'coverage': sweep['coverage'], 'items': sweep['items']}
    updated = compose(current, research, ended, check_sources=False)
    evidence, skipped = [], []
    if updated:
        retained = {item['id'] for item in current['items']}
        evidence, skipped = verify_findings(
            [item for item in updated['items'] if item['id'] not in retained])
        if skipped:
            skipped_ids = {entry['item_id'] for entry in skipped}
            research['items'] = [item for item in sweep['items'] if item['id'] not in skipped_ids]
            updated = compose(current, research, ended, check_sources=False)
    feed = json.loads(serialize_feed(checked_feed(current, updated, ended)))
    receipt = {
        'version': 1, 'slot': slot.isoformat(), 'operator': sweep['operator'], 'attempt_id': attempt_id,
        'started_at': started.isoformat(), 'completed_at': ended.isoformat(),
        'coverage': sorted(sweep['coverage']), 'outcome': 'on-time' if ended < slot + GRACE else 'late',
        'incident': sweep['incident'], 'validation_revision': revision, 'base_commit_sha': base,
        'feed_blob_sha': blob_sha(feed), 'feed_status': feed['last_check_status'],
        'source_checks': evidence,
    }
    if sweep.get('manual') is True:
        receipt['outcome'] = 'manual'
    if skipped:
        receipt['source_skips'] = skipped
    return {FEED: feed, receipt_path(slot): receipt}


def verify_readback(expected, actual, actual_sha, commit):
    """Strictly verify the feed, receipt and feed blob SHA from the published tree."""
    path, = expected.keys() - {FEED}
    validate_feed(actual[FEED])
    if (actual != expected or actual_sha != expected[path]['feed_blob_sha']
            or not HASH.fullmatch(commit)):
        raise VerificationFailed('Published feed, receipt or blob SHA differs from the candidate')
    return {'commit_sha': commit, 'file_sha': actual_sha, 'readback': 'verified'}


class Publisher(GitHub):
    def __init__(self, branch):
        if not BRANCH.fullmatch(branch):
            raise ValueError('Only main and Scout test branches are supported')
        super().__init__()
        self.branch = branch

    def call(self, path, payload=None, method=None):
        return request(API + path, self.token, payload, method, timeout=7)

    def head(self):
        return self.call('/git/ref/heads/' + self.branch)['object']['sha']

    def feed_object(self, ref):
        return self.call('/contents/' + FEED + '?ref=' + ref)

    def inspect(self, path):
        """Recover a receipt after a lost response using the commit which added it."""
        history = self.call('/commits?sha=' + self.branch + '&per_page=1&path=' + path)
        if not history:
            raise VerificationFailed('Receipt exists but its publication commit is unavailable')
        commit = history[0]['sha']
        receipt = self.read(path, commit)
        feed = validate_feed(self.read(FEED, commit))
        base, = self.call('/git/commits/' + commit)['parents']
        published_slot = parse_slot(receipt['slot'], manual=receipt['outcome'] == 'manual')
        if (base['sha'] != receipt['base_commit_sha'] or receipt_path(published_slot) != path
                or self.feed_object(commit)['sha'] != receipt['feed_blob_sha']
                or blob_sha(feed) != receipt['feed_blob_sha']
                or feed['last_check_status'] != receipt['feed_status']
                or timestamp(feed['last_checked_at'], 'last_checked_at')
                != timestamp(receipt['completed_at'], 'completed_at')):
            raise VerificationFailed('Receipt does not match the publication commit')
        return {**receipt, 'commit_sha': commit, 'readback': 'verified',
                'site_visibility': 'pending independent monitor'}

    def write_slot(self, base, files):
        path, = files.keys() - {FEED}
        if not path.startswith(RECEIPTS):
            raise ValueError('Unexpected receipt path')
        if self.head() != base:
            raise HeadChanged('Branch moved before write')
        tree = self.call('/git/commits/' + base)['tree']['sha']
        tree = self.call('/git/trees', {'base_tree': tree, 'tree': [
            {'path': name, 'mode': '100644', 'type': 'blob', 'content': encode(value)}
            for name, value in files.items()]})['sha']
        receipt = files[path]
        commit = self.call('/git/commits', {
            'message': 'Scout: ' + receipt['slot'] + ' (' + receipt['operator'] + ')',
            'tree': tree, 'parents': [base]})['sha']
        try:
            self.call('/git/refs/heads/' + self.branch, {'sha': commit, 'force': False}, 'PATCH')
        except (RuntimeError, OSError) as error:
            observed = self.head()
            if observed != commit and self.read(path, observed, optional=True) != receipt:
                if observed != base:
                    raise HeadChanged('Branch advanced during publication') from error
                raise
        # The branch must contain this immutable receipt even if a later run changed its feed.
        for retry in range(3):
            try:
                ref = self.head()
                if self.read(path, ref, optional=True) != receipt:
                    raise VerificationFailed('Receipt missing from current branch')
                actual = {name: self.read(name, commit) for name in files}
                return verify_readback(files, actual, self.feed_object(commit)['sha'], commit)
            except (RuntimeError, OSError, ValueError) as error:
                if retry == 2:
                    raise VerificationFailed('GitHub readback failed after three attempts') from error
                time.sleep(2 ** retry)


def publish(publisher, sweep, revision, clock=now):
    """Refetch and reconcile each retry. Recover already published attempts without rewriting."""
    slot = sweep_slot(sweep)
    path = receipt_path(slot)
    attempt = uuid.uuid4().hex
    for retry in range(3):
        try:
            base = publisher.head()
            if publisher.read(path, base, optional=True) is not None:
                return publisher.inspect(path)
            current = publisher.read(FEED, base)
            if timestamp(current['last_checked_at'], 'last_checked_at') >= slot:
                raise VerificationFailed('Feed covers the slot window without an exact receipt; reconcile before retrying')
            files = prepare(current, sweep, base, revision, clock(), attempt)
            return {**files[path], **publisher.write_slot(base, files),
                    'site_visibility': 'pending independent monitor'}
        except (HeadChanged, OSError, VerificationFailed):
            if retry == 2:
                raise
            time.sleep(2 ** retry)


def monitor(publisher, slot, clock, recovery_exhausted=False):
    """Determine monitor action separately from feed freshness and primary success."""
    head = publisher.head()
    feed = validate_feed(publisher.read(FEED, head))
    checked = timestamp(feed['last_checked_at'], 'last_checked_at')
    path = receipt_path(slot)
    report = {'slot': slot.isoformat(), 'public_feed_checked_at': checked.isoformat(),
              'feed_fresh_for_slot': checked >= slot, 'primary_verified': False}
    if publisher.read(path, head, optional=True) is not None:
        receipt = publisher.inspect(path)
        return {**report, 'action': 'stand_down', 'receipt': receipt,
                'primary_verified': receipt['operator'] == 'chatgpt'}
    if recovery_exhausted or clock >= slot + SLOT_LENGTH:
        return {**report, 'action': 'alarm', 'alarm_key': 'scout-all-stop:' + slot.isoformat(),
                'outcome': 'unknown' if checked >= slot else 'missed'}
    if checked >= slot:
        return {**report, 'action': 'reconcile_receipt'}
    return {**report, 'action': 'recover' if clock >= slot + GRACE else 'wait'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--branch', default='main')
    sub = parser.add_subparsers(dest='command', required=True)
    publish_cmd = sub.add_parser('publish')
    publish_cmd.add_argument('sweep', type=Path)
    publish_cmd.add_argument('--revision', required=True)
    prepare_cmd = sub.add_parser('prepare')
    prepare_cmd.add_argument('sweep', type=Path)
    prepare_cmd.add_argument('current_feed', type=Path)
    prepare_cmd.add_argument('--base', required=True)
    prepare_cmd.add_argument('--revision', required=True)
    verify_cmd = sub.add_parser('verify')
    verify_cmd.add_argument('intended', type=Path)
    verify_cmd.add_argument('readback', type=Path)
    verify_cmd.add_argument('--commit', required=True)
    verify_cmd.add_argument('--file-sha', required=True)
    inspect_cmd = sub.add_parser('inspect')
    inspect_cmd.add_argument('slot')
    inspect_cmd.add_argument('--manual', action='store_true')
    monitor_cmd = sub.add_parser('monitor')
    monitor_cmd.add_argument('slot')
    monitor_cmd.add_argument('--recovery-exhausted', action='store_true')
    args = parser.parse_args()
    if args.command == 'prepare':
        sweep = json.loads(args.sweep.read_bytes())
        current = json.loads(args.current_feed.read_bytes())
        if timestamp(current['last_checked_at'], 'last_checked_at') >= sweep_slot(sweep):
            raise VerificationFailed('Feed covers the slot window; verify the receipt before any write')
        output = prepare(current, sweep, args.base, args.revision, now(), uuid.uuid4().hex)
    elif args.command == 'verify':
        output = verify_readback(json.loads(args.intended.read_bytes()), json.loads(args.readback.read_bytes()),
                                 args.file_sha, args.commit)
    elif args.command == 'inspect':
        output = Publisher(args.branch).inspect(receipt_path(parse_slot(args.slot, manual=args.manual)))
    elif args.command == 'monitor':
        output = monitor(Publisher(args.branch), parse_slot(args.slot), now(), args.recovery_exhausted)
    else:
        output = publish(Publisher(args.branch), json.loads(args.sweep.read_bytes()), args.revision)
    print(encode(output), end='')


if __name__ == '__main__':
    main()
