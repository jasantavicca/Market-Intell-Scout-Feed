"""Shared gated publisher for ChatGPT and Muse; no research or heartbeat synthesis."""
import argparse
import json
from pathlib import Path
from runner import GitHub, FEED
from schema import serialize_feed, validate_feed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--expected-head', required=True)
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    candidate = json.loads(serialize_feed(json.loads(args.candidate.read_text())))
    if args.validate_only:
        print('Strict Scout serialization gate passed; no publication.')
        return
    gh = GitHub()
    if gh.head() != args.expected_head:
        raise RuntimeError('Concurrent writer; rebuild candidate from current main')
    validate_feed(gh.read(FEED, args.expected_head))
    sha = gh.publish(args.expected_head, {FEED: candidate})
    print('Strict GitHub readback passed; commit:', sha)


if __name__ == '__main__':
    main()
