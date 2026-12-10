"""
HTTP client for the VEX Events API (formerly the RobotEvents v2 API).

    Base URL:  https://events.vex.com/api/v2
    Auth:      header  "Authorization: Bearer <token>"
    Key:       request one at https://events.vex.com/api/v2/accessRequest/create

Two kinds of calls:
    get_one(path)          -> one object, e.g. /teams/12345
    get_all(path, params)  -> a list, following the API's pages for you

Results are cached for `ttl` seconds. Many phones refreshing at once
cost only one API call per cache period. If the API fails, we serve
the last good copy (if we have one) so the screen doesn't go blank.

DemoClient in demo.py has the same two methods, so the rest of the app
can't tell (and doesn't care) whether it's talking to the real API.
"""

import threading
import time

import requests


class ApiError(Exception):
    """Something went wrong talking to the API."""


def _cache_key(path, params):
    items = []
    for key, value in sorted((params or {}).items()):
        if isinstance(value, (list, tuple)):
            items.append((key, tuple(str(v) for v in value)))
        else:
            items.append((key, str(value)))
    return (path, tuple(items))


class VexClient:
    def __init__(self, base_url, token, timeout=15):
        if not token:
            raise ApiError("VEX_API_TOKEN is not set. Add it to .env, or set DEMO_MODE=true.")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        })
        self._cache = {}
        self._lock = threading.Lock()

    # ---- public --------------------------------------------------------
    def get_one(self, path, params=None, ttl=60):
        return self._cached(path, params, ttl, lambda: self._request(path, params))

    def get_all(self, path, params=None, ttl=60):
        return self._cached(path, params, ttl, lambda: self._all_pages(path, params))

    # ---- internals -----------------------------------------------------
    def _cached(self, path, params, ttl, fetch):
        key = _cache_key(path, params)
        now = time.time()
        with self._lock:
            hit = self._cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
        try:
            data = fetch()
        except ApiError:
            if hit:                      # stale data beats no data at a tournament
                return hit[1]
            raise
        with self._lock:
            self._cache[key] = (now, data)
        return data

    def _request(self, path, params=None):
        try:
            resp = self.session.get(self.base_url + path, params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise ApiError(f"Can't reach the VEX API ({exc.__class__.__name__})") from exc
        if resp.status_code == 401:
            raise ApiError("The VEX API rejected the token (401). Check VEX_API_TOKEN.")
        if resp.status_code == 404:
            raise ApiError(f"Not found: {path}")
        if resp.status_code == 429:
            raise ApiError("Too many requests to the VEX API (429). Try a longer cache time.")
        if not resp.ok:
            raise ApiError(f"VEX API error {resp.status_code} for {path}")
        return resp.json()

    def _all_pages(self, path, params=None):
        params = dict(params or {})
        params["per_page"] = 250
        items, page = [], 1
        while True:
            params["page"] = page
            body = self._request(path, params)
            items.extend(body.get("data", []))
            last = body.get("meta", {}).get("last_page", 1) or 1
            if page >= last or page >= 20:      # 20 pages = 5000 items: a safety stop
                return items
            page += 1
