"""
A small log of every run (made / paused / resumed / failed / nothing to do), kept in
data/run_log.json, for the weekly Telegram summary.
"""
import datetime as dt
import json
import os

PATH = os.path.join(os.path.dirname(__file__), "..", "data", "run_log.json")
KEEP = 500


def read():
    try:
        data = json.load(open(PATH, encoding="utf-8"))
        return data if isinstance(data, dict) else {"runs": []}
    except Exception:
        return {"runs": []}


def log(job, outcome, title="", reason=""):
    data = read()
    data.setdefault("runs", []).append({"time": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                        "job": job, "outcome": outcome, "title": title, "reason": str(reason)[:300]})
    data["runs"] = data["runs"][-KEEP:]
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
