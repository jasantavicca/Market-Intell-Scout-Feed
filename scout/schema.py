"""Strict scout-feed-v1 publication gate; no network or third-party dependencies."""
import copy
import datetime as dt
import json
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/Detroit')
GRADES = ('confirmed', 'corroborated', 'single-source', 'unverified')
ITEM_KEYS = {'id', 'observed_at', 'title', 'summary', 'tickers', 'sectors',
             'evidence_grade', 'observations', 'key_finding', 'sources', 'status', 'supersedes'}
FEED_KEYS = {'feed_version', 'generated_at', 'as_of_et', 'items',
             'last_checked_at', 'last_check_status'}


def text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Missing/invalid ' + name)


def timestamp(value, name):
    text(value, name)
    if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)', value):
        raise ValueError('Invalid ISO timestamp: ' + name)
    stamp = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.utcoffset() != stamp.astimezone(ET).utcoffset():
        raise ValueError('Timestamp must carry Detroit offset: ' + name)
    return stamp


def validate_item(item):
    if not isinstance(item, dict) or set(item) != ITEM_KEYS:
        raise ValueError('Item keys violate scout-feed-v1')
    for key in ('id', 'title', 'summary', 'key_finding'):
        text(item[key], key)
    if not re.fullmatch(r'scout-\d{8}-\d{4}-[a-z0-9-]+', item['id']):
        raise ValueError('Invalid item ID')
    timestamp(item['observed_at'], 'observed_at')
    for key in ('tickers', 'sectors'):
        if not isinstance(item[key], list):
            raise ValueError('Invalid ' + key)
        for value in item[key]:
            text(value, key)
    if item['evidence_grade'] not in GRADES:
        raise ValueError('Invalid evidence grade')
    if item['status'] not in ('new', 'updated', 'resolved', 'invalidated'):
        raise ValueError('Invalid status')
    if item['supersedes'] is not None:
        text(item['supersedes'], 'supersedes')
    for key, fields in [('observations', {'label', 'value'}), ('sources', {'title', 'url'})]:
        if not isinstance(item[key], list) or not item[key]:
            raise ValueError('Missing ' + key)
        for row in item[key]:
            if not isinstance(row, dict) or set(row) != fields:
                raise ValueError('Invalid ' + key)
            for value in row.values():
                text(value, key)
            if key == 'sources':
                url = row['url']
                parsed = urlsplit(url)
                if (parsed.scheme.lower() not in ('http', 'https') or not parsed.hostname
                        or parsed.username or parsed.password or re.search(r'\s', url)):
                    raise ValueError('Invalid source URL')
                parsed.port  # Reject malformed ports too.


def validate_feed(feed):
    if not isinstance(feed, dict) or set(feed) != FEED_KEYS:
        raise ValueError('Feed keys violate scout-feed-v1')
    if feed['feed_version'] != 'scout-feed-v1':
        raise ValueError('Invalid feed_version')
    generated = timestamp(feed['generated_at'], 'generated_at')
    checked = timestamp(feed['last_checked_at'], 'last_checked_at')
    text(feed['as_of_et'], 'as_of_et')
    if checked < generated:
        raise ValueError('Check predates publication')
    if feed['last_check_status'] not in ('new_findings', 'no_new_findings'):
        raise ValueError('Invalid last_check_status')
    if not isinstance(feed['items'], list) or not 1 <= len(feed['items']) <= 5:
        raise ValueError('Feed must contain 1 to 5 items')
    ids = set()
    for item in feed['items']:
        validate_item(item)
        if item['id'] in ids:
            raise ValueError('Duplicate item ID')
        ids.add(item['id'])
        if timestamp(item['observed_at'], 'observed_at') > checked:
            raise ValueError('Observation is after completed check')
    return feed


def normalize_item(item):
    item = copy.deepcopy(item)
    if isinstance(item, dict) and isinstance(item.get('evidence_grade'), str):
        grade = re.sub(r'[_\s]+', '-', item['evidence_grade'].strip().lower())
        if grade in GRADES:
            item['evidence_grade'] = grade
    return item


def serialize_feed(feed):
    """Only recognized spelling variants change; strict readback never normalizes."""
    feed = copy.deepcopy(feed)
    if isinstance(feed, dict) and isinstance(feed.get('items'), list):
        feed['items'] = [normalize_item(item) for item in feed['items']]
    serialized = json.dumps(feed, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    validate_feed(json.loads(serialized))
    return serialized
