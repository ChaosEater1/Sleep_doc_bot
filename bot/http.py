import time
import requests

import os
from urllib.parse import urlparse

# Wikimedia asks bots to say who they are and how to reach the owner.
_repo = os.environ.get("GITHUB_REPOSITORY", "")
UA = ("DocumentaryBot/1.1 (personal YouTube documentary project; "
      + (f"https://github.com/{_repo}" if _repo else "contact via GitHub") + ")")

session = requests.Session()
session.headers["User-Agent"] = UA
_last_api = [0.0]
API_GAP = 0.5  # seconds between API requests, so busy shared machines don't get told to slow down


def get_json(url, params=None, tries=6):
    """GET JSON patiently: when a site says it's busy (429/5xx), wait as long as it asks (or longer each
    time, up to a minute) before trying again. The final error names the site and the reason."""
    host = urlparse(url).netloc
    for i in range(tries):
        gap = time.time() - _last_api[0]
        if gap < API_GAP:
            time.sleep(API_GAP - gap)
        _last_api[0] = time.time()
        try:
            r = session.get(url, params=params, timeout=30)
            if r.status_code in (429, 500, 502, 503, 504):
                wait = int(r.headers.get("retry-after", 0) or 0) if str(r.headers.get("retry-after", "")).isdigit() else 0
                raise requests.HTTPError(f"{host} answered {r.status_code}", response=r) if i == tries - 1 else \
                    _Busy(max(wait, (5, 10, 20, 30, 60)[min(i, 4)]))
            r.raise_for_status()
            return r.json()
        except _Busy as b:
            print(f"  ! {host} is busy, waiting {b.wait}s…")
            time.sleep(min(b.wait, 120))
        except requests.HTTPError as e:
            if i == tries - 1 or (e.response is not None and e.response.status_code in (400, 401, 403, 404)):
                code = e.response.status_code if e.response is not None else "?"
                raise requests.HTTPError(f"{host} answered {code}", response=e.response) from e
            time.sleep(5 * (i + 1))
        except requests.RequestException as e:
            if i == tries - 1:
                raise requests.ConnectionError(f"{host}: {type(e).__name__}") from e
            time.sleep(5 * (i + 1))


class _Busy(Exception):
    def __init__(self, wait):
        super().__init__(f"busy, wait {wait}s")
        self.wait = wait


_last_dl = [0.0]


def download(url, path, tries=6):
    for i in range(tries):
        gap = time.time() - _last_dl[0]
        if gap < 0.6:  # stay polite: Wikimedia refuses bots that fetch too fast
            time.sleep(0.6 - gap)
        _last_dl[0] = time.time()
        try:
            with session.get(url, timeout=60, stream=True) as r:
                if r.status_code == 429 or r.status_code >= 500:
                    wait = int(r.headers.get("retry-after", 0) or 0) or 5 * (i + 1)
                    time.sleep(min(wait, 60))
                    raise requests.HTTPError(str(r.status_code))
                r.raise_for_status()
                with open(path, "wb") as f:
                    for chunk in r.iter_content(1 << 16):
                        f.write(chunk)
            return path
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))
