"""
GitHub machine time used this month by this repo's workflows, and a one-time-per-month Telegram
warning when it passes config.MINUTES_WARN_AT of the free allowance.

    python tools/minutes.py          # print usage; warn on Telegram if over the limit (once a month)

Counts each job's run time rounded up to the minute, the way GitHub bills it. Only this repo is
counted: other private repos on your account share the same 2,000 free minutes.
"""
import datetime as dt
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import config  # noqa: E402
from bot import runlog  # noqa: E402
from bot.http import session  # noqa: E402


def _api(path, **params):
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not repo or not token:
        raise RuntimeError("needs GITHUB_REPOSITORY and GITHUB_TOKEN (runs inside GitHub Actions)")
    r = session.get(f"https://api.github.com/repos/{repo}{path}", params=params, timeout=60,
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    r.raise_for_status()
    return r.json()


def _t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def used_this_month():
    start = dt.date.today().replace(day=1).isoformat()
    total, page = 0, 1
    while True:
        runs = _api("/actions/runs", created=f">={start}", per_page=100, page=page).get("workflow_runs", [])
        for run in runs:
            for job in _api(f"/actions/runs/{run['id']}/jobs", per_page=100).get("jobs", []):
                if job.get("started_at") and job.get("completed_at"):
                    secs = (_t(job["completed_at"]) - _t(job["started_at"])).total_seconds()
                    total += math.ceil(max(secs, 1) / 60)
        if len(runs) < 100:
            return total
        page += 1


def check(send=True):
    mins = used_this_month()
    share = mins / config.GITHUB_FREE_MINUTES
    print(f"GitHub minutes this month (this repo): {mins} of {config.GITHUB_FREE_MINUTES} ({share:.0%})")
    month = dt.date.today().strftime("%Y-%m")
    if share >= config.MINUTES_WARN_AT and send:
        data = runlog.read()
        if data.get("minutes_warned") != month:
            from bot import deliver
            deliver.telegram_text(
                f"⚠️ GitHub machine time: {mins} of your {config.GITHUB_FREE_MINUTES} free minutes used this month "
                f"({share:.0%}). If it runs out, runs stop until next month (or GitHub bills you, if you've added a "
                "payment method). Options: make the repo public (unlimited free minutes), or run Gemini documentaries "
                "on fewer nights (GEMINI_DOC_DAYS in config.py).")
            data["minutes_warned"] = month
            import json
            json.dump(data, open(runlog.PATH, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return mins


if __name__ == "__main__":
    try:
        check()
    except Exception as e:
        print("Could not check GitHub minutes:", e)
