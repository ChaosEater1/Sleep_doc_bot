"""
Save the bot's data files (topic lists, backlog, run log, documentary progress) to the repo
WITHOUT clobbering what another job saved meanwhile.

Instead of a plain commit, this fetches the latest version, MERGES the two (every topic either
side added is kept), and pushes, retrying if another job pushed in between. Damaged files are
repaired on the way. Used by every workflow:

    python tools/save_data.py "commit message" [--owner-progress]

--owner-progress: this job owns data/doc_progress.json (the Gemini documentary job), so its
copy wins. Every other job keeps whatever the repo has for that file.
"""
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = "data"
FILES = ["used_topics.json", "skipped_topics.json", "used_images.json", "run_log.json", "doc_progress.json",
         "series_progress.json"]


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=check)


def parse(text, default):
    if text is None:
        return default
    try:
        return json.loads(text)
    except ValueError:  # damaged: rescue the entries we can
        if isinstance(default, list):
            titles = re.findall(r'"title":\s*"((?:[^"\\]|\\.)*)"', text)
            return [{"title": json.loads(f'"{t}"')} for t in dict.fromkeys(titles)]
        return default


def norm(t):
    return re.sub(r"[^a-z0-9]", "", str(t).lower())


def union(remote, local, key):
    out, seen = [], set()
    for x in (remote if isinstance(remote, list) else []) + (local if isinstance(local, list) else []):
        if not isinstance(x, dict):
            continue
        k = key(x)
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def merge(name, remote, local, owner_progress):
    if name == "used_images.json":  # pictures already used in a video: never lose one
        return sorted({x for x in (remote or []) + (local or []) if isinstance(x, str)})
    if name == "used_topics.json":
        return union(remote, local, lambda x: (norm(x["title"]), x.get("kind", "short"), str(x.get("date", ""))))
    if name == "skipped_topics.json":
        return union(remote, local, lambda x: (norm(x["title"]), str(x.get("date", ""))))
    if name == "backlog.json":
        by = {}
        for x in (remote or []) + (local or []):
            if not isinstance(x, dict) or "title" not in x:
                continue
            k = norm(x["title"])
            old = by.get(k)
            # a finished status (used/rejected) is never undone by a "ready" copy; otherwise the later copy wins
            if old is None or x.get("status") != "ready" or old.get("status") == "ready":
                by[k] = x
        return list(by.values())
    if name == "run_log.json":
        r = remote if isinstance(remote, dict) else {}
        l = local if isinstance(local, dict) else {}
        runs = union(r.get("runs", []), l.get("runs", []), lambda x: (x.get("time"), x.get("job"), x.get("outcome"), x.get("title")))
        runs.sort(key=lambda x: x.get("time", ""))
        return {**r, **{k: v for k, v in l.items() if k != "runs"}, "runs": runs[-500:]}
    if name in ("doc_progress.json", "series_progress.json"):
        if owner_progress:
            return local if isinstance(local, dict) else {}
        return remote if isinstance(remote, dict) else (local if isinstance(local, dict) else {})
    return local


def main():
    msg = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "Update bot data"
    owner = "--owner-progress" in sys.argv
    branch = os.environ.get("GITHUB_REF_NAME") or git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    defaults = {"run_log.json": {"runs": []}, "doc_progress.json": {}, "series_progress.json": {}}
    local = {}
    for f in FILES:
        p = os.path.join(ROOT, DATA, f)
        local[f] = parse(open(p, encoding="utf-8").read(), defaults.get(f, [])) if os.path.exists(p) else None
    git("config", "user.name", "shorts-bot", check=False)
    git("config", "user.email", "shorts-bot@users.noreply.github.com", check=False)
    for attempt in range(8):
        git("fetch", "origin", branch)
        merged = {}
        for f in FILES:
            r = git("show", f"origin/{branch}:{DATA}/{f}", check=False)
            remote = parse(r.stdout, defaults.get(f, [])) if r.returncode == 0 else None
            if local[f] is None and remote is None:
                continue
            merged[f] = merge(f, remote, local[f], owner)
        git("reset", "--hard", f"origin/{branch}")
        os.makedirs(os.path.join(ROOT, DATA), exist_ok=True)  # the repo may not have a data folder yet
        for f, v in merged.items():
            tmp = os.path.join(ROOT, DATA, f + ".tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(v, fh, indent=1, ensure_ascii=False)
            os.replace(tmp, os.path.join(ROOT, DATA, f))
        git("add", *[f"{DATA}/{f}" for f in merged])
        if git("diff", "--cached", "--quiet", check=False).returncode == 0:
            print("Data already up to date: nothing to save.")
            return
        git("commit", "-m", msg)
        if git("push", "origin", f"HEAD:{branch}", check=False).returncode == 0:
            print(f"Saved data ({', '.join(merged)}).")
            return
        print(f"  another job saved at the same moment; merging again (try {attempt + 2})…")
        time.sleep(5 + attempt * 5)
    sys.exit("Could not save the data files after several tries.")


if __name__ == "__main__":
    main()
