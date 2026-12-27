import time
import requests

UA = "HistoryShortsBot/1.0 (personal YouTube Shorts project; contact via GitHub)"

session = requests.Session()
session.headers["User-Agent"] = UA


def get_json(url, params=None, tries=4):
    for i in range(tries):
        try:
            r = session.get(url, params=params, timeout=30)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"{r.status_code}")
            r.raise_for_status()
            return r.json()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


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
