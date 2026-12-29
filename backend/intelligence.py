"""Read-only public security context. No external instructions enter the agent.
Only aggregate counts and timestamps are retained, never exploit details or payloads.
"""
from datetime import datetime, timedelta, timezone
import json
import httpx

SOURCES = {
    'cisa': {'name': 'CISA KEV catalog', 'description': 'Total known exploited vulnerabilities in the public catalog', 'url': 'https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json', 'documentation': 'https://github.com/cisagov/kev-data'},
    'nvd': {'name': 'NIST National Vulnerability Database', 'description': 'CVE records published within the past seven days', 'url': 'https://services.nvd.nist.gov/rest/json/cves/2.0', 'documentation': 'https://nvd.nist.gov/developers/vulnerabilities'},
}
COOLDOWN = timedelta(hours=2)
MAX_BYTES = 5 * 1024 * 1024

def fetch_count(source, now):
    """Fixed URLs, bounded responses, no user inputs, redirects, or private credentials."""
    params = {}
    if source == 'nvd':
        params = {'pubStartDate': (now-timedelta(days=7)).isoformat(timespec='milliseconds'), 'pubEndDate': now.isoformat(timespec='milliseconds'), 'resultsPerPage': 1, 'noRejected': ''}
    with httpx.Client(timeout=12, follow_redirects=False, headers={'User-Agent': 'JARVIS-2.0-educational-security-dashboard', 'Accept': 'application/json'}) as client:
        with client.stream('GET', SOURCES[source]['url'], params=params) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data) > MAX_BYTES: raise ValueError('Oversized public response')
    payload = json.loads(data)
    count = payload['count' if source == 'cisa' else 'totalResults']
    if type(count) is not int or count < 0: raise ValueError('Invalid aggregate count')
    return count

def listing(store):
    def read(t):
        return [{'id': key, 'name': meta['name'], 'description': meta['description'], 'documentation': meta['documentation'], **(t.get_intelligence(key) or {'status':'not_synced', 'count':None, 'last_success':None, 'last_attempt':None})} for key,meta in SOURCES.items()]
    return store.read(read)

def refresh(store):
    now = datetime.now(timezone.utc)
    for key in SOURCES:
        def claim(t):
            prior = t.get_intelligence(key) or {'count':None, 'last_success':None, 'last_attempt':None}
            if prior['last_attempt'] and now-datetime.fromisoformat(prior['last_attempt']) < COOLDOWN: return None
            t.save_intelligence(key, {**prior, 'last_attempt':now.isoformat(), 'status':'refreshing'})
            return prior
        prior = store.write(claim)
        if prior is None: continue
        try:
            count = fetch_count(key, now)
            result = {'count':count, 'last_success':datetime.now(timezone.utc).isoformat(), 'status':'ok'}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            result = {'count':prior['count'], 'last_success':prior['last_success'], 'status':'unavailable'}
        store.write(lambda t:t.save_intelligence(key,{**result,'last_attempt':now.isoformat()}))
    return listing(store)
