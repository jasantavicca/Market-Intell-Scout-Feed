"""Bounded public HTTPS source verification, including proxy-only runtimes."""
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import json
import subprocess
import urllib.parse

RESOLVERS = ('https://dns.google/resolve', 'https://cloudflare-dns.com/dns-query')
TIMEOUT = 8
MAX_REDIRECTS = 3


def request(url, *, dns=False):
    command = ['curl', '-q', '--silent', '--show-error', '--max-time', str(TIMEOUT),
               '--proto', '=https', '--user-agent', 'Tactical-Scout/1',
               '--write-out', '\n%{http_code} %{redirect_url}']
    if dns:
        command.extend(['--header', 'Accept: application/dns-json', '--max-filesize', '65536'])
    else:
        command.extend(['--output', '/dev/null'])
    try:
        result = subprocess.run([*command, '--url', url], capture_output=True, timeout=TIMEOUT + 1)
    except subprocess.TimeoutExpired:
        raise OSError('HTTPS transfer timed out') from None
    if result.returncode:
        raise OSError(f'HTTPS transport failed (curl exit {result.returncode})')
    body, _, metadata = result.stdout.rpartition(b'\n')
    code, _, redirect = metadata.decode().partition(' ')
    return int(code), redirect, body


def resolve_public(host):
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        addresses = None
        for resolver in RESOLVERS:
            try:
                answers = []
                for family, record_type in (('A', 1), ('AAAA', 28)):
                    query = urllib.parse.urlencode({'name': host, 'type': family})
                    status, _, body = request(resolver + '?' + query, dns=True)
                    if status != 200:
                        raise OSError('DNS HTTPS response failed')
                    data = json.loads(body)
                    if data['Status'] != 0:
                        raise OSError('DNS lookup failed')
                    answers.extend(ipaddress.ip_address(row['data']) for row in data.get('Answer', [])
                                   if row['type'] == record_type)
                if not answers:
                    raise OSError('No DNS addresses')
                addresses = answers
                break
            except (OSError, ValueError, KeyError, TypeError):
                continue
        if addresses is None:
            raise OSError('Public DNS lookup failed via both resolvers')
    if not all(address.is_global for address in addresses):
        raise ValueError('Non-public source address')


def verify(url):
    visited = set()
    for _ in range(MAX_REDIRECTS + 1):
        parsed = urllib.parse.urlsplit(url)
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or parsed.port not in (None, 443)
                or any(char.isspace() for char in url) or url in visited):
            raise ValueError('Invalid public HTTPS source or redirect')
        visited.add(url)
        resolve_public(parsed.hostname)
        status, redirect, _ = request(url)
        if status == 200:
            return {'final_url': url, 'http_status': 200}
        if status not in (301, 302, 303, 307, 308) or not redirect:
            raise OSError('Source HTTP ' + str(status))
        url = urllib.parse.urljoin(url, redirect)
    raise OSError('Source redirect limit exceeded')


def verify_findings(items):
    """Return source checks and skips after exhausting each finding independently."""
    def verify_item(item):
        failures = []
        for source in item['sources']:
            try:
                return {'item_id': item['id'], 'url': source['url'], **verify(source['url']),
                        'prior_failures': failures}
            except (OSError, ValueError) as exc:
                failures.append(type(exc).__name__ + ': ' + str(exc))
        return {'item_id': item['id'], 'prior_failures': failures}

    checks, skips = [], []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for result in pool.map(verify_item, items):
            (checks if 'http_status' in result else skips).append(result)
    return checks, skips
