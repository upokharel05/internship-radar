import argparse
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .ai import Gemini
from .eligibility import analyze, now
from .extract import extract, recover_overlap
from .http import AccessError, Client, Closed
from .sources import SIMPLIFY, fetch_intern, parse_simplify, stable

STATE = Path("data/state.json")
FEED = Path("public/data/jobs.json")
VERSION = "3"


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    os.replace(tmp, path)


def read(path, default):
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else default


def load_state():
    state = read(STATE, {"jobs": {}, "history":[]})
    if "shards" in state:
        state["jobs"] = {}
        for name in state["shards"]:
            state["jobs"].update(json.loads((STATE.parent/"jobs"/name).read_text(encoding="utf8")))
    return state


def persist(state):
    # Switch the manifest only after writing all new shards. Existing snapshots
    # remain readable if the process is interrupted before that switch.
    parts = {}
    for uid, job in state["jobs"].items():
        parts.setdefault(uid[:2], {})[uid] = job
    names = []
    folder = STATE.parent/"jobs"
    for prefix, records in sorted(parts.items()):
        digest = stable(json.dumps(records, sort_keys=True, ensure_ascii=False))
        name = f"{prefix}-{digest}.json"
        if not (folder/name).exists():
            save(folder/name, records)
        names.append(name)
    save(STATE, {**{k:v for k,v in state.items() if k != "jobs"}, "shards":names})
    current = set(names)
    for path in folder.glob("??-*.json"):
        if path.name not in current:
            path.unlink()


def merge(jobs, rows, complete, stamp):
    by_source = {key: j for j in jobs.values() for key in j["sources"]}
    by_url = {u: j for j in jobs.values() for u in (j["url"], j.get("application")) if u}
    seen = set()
    for row in rows:
        key = row["source"] + ":" + row["native"]
        seen.add(key)
        j = by_source.get(key) or by_url.get(row["url"])
        if not j:
            uid = stable(key)
            j = jobs[uid] = dict(id=uid, discovered=stamp, sources={}, aliases=[], analysis=analyze(""), checked=0)
        prev = j["sources"].get(key, {})
        fingerprint = stable(json.dumps(row, sort_keys=True))
        if prev.get("hash") != fingerprint or not prev.get("active"):
            j["changed"] = stamp
            j["dirty"] = True
            j["closed"] = False
            if not j.get("url") or row["source"] == "SimplifyJobs" or j["url"] == prev.get("url"):
                j.update({k: row[k] for k in ("company", "title", "location", "terms", "category", "url", "posted")})
        j["sources"][key] = dict(name=row["source"], origin=row["origin"], url=row["url"], hash=fingerprint, active=True)
        by_source[key] = by_url[row["url"]] = j
    for key, j in by_source.items():
        if complete and key.startswith(complete + ":") and key not in seen:
            j["sources"][key]["active"] = False


def active(j):
    return not j.get("closed") and any(s["active"] for s in j["sources"].values())


@contextmanager
def writer_lock():
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with (STATE.parent / ".writer.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def deduplicate(jobs):
    index = {}
    for j in sorted(list(jobs.values()), key=lambda x: (x["discovered"], x["id"])):
        url = j.get("application") or j["url"]
        if url not in index:
            index[url] = j
            continue
        keep = index[url]
        keep["sources"].update(j["sources"])
        keep["aliases"].extend([j["id"], *j["aliases"]])
        if j["checked"] > keep["checked"] and j.get("description"):
            for k in ("application", "analysis", "description", "checked", "signature", "compensation", "closed", "error"):
                if k in j:
                    keep[k] = j[k]
        del jobs[j["id"]]


def publish(state):
    rows = []
    for j in state["jobs"].values():
        analysis = j["analysis"]
        rows.append({**{k:j.get(k, "") for k in ("id", "aliases", "title", "company", "location", "category", "posted", "discovered", "application", "url", "compensation")},
                     **{k:analysis[k] for k in ("status", "confidence", "explanation", "quotes", "analyzed")},
                     "sources":sorted({s["name"] for s in j["sources"].values()}), "active":active(j), "pending":not j["checked"]})
    save(FEED, dict(jobs=rows, run=state.get("run"), lastSuccess=state.get("lastSuccess")))


def run(batch):
    state = load_state()
    jobs = state["jobs"]
    stamp = now()
    clock = time.time()
    errors = {}
    client = Client()
    total = {}
    try:
        rows = parse_simplify(client.get(SIMPLIFY).text)
        merge(jobs, rows, "SimplifyJobs", stamp)
        total["SimplifyJobs"] = len(rows)
    except Exception as exc:
        errors["SimplifyJobs"] = type(exc).__name__
    try:
        rows = fetch_intern(client)
        merge(jobs, rows, "Intern List", stamp)
        total["Intern List"] = len(rows)
    except Exception as exc:
        errors["Intern List"] = type(exc).__name__
    day = stamp[:10]
    quota_file = Path("data/quota.json")
    ledger = read(quota_file, {})
    if ledger.get("day") != day:
        ledger = dict(day=day, count=0)
    gemini = Gemini(ledger, lambda: save(quota_file, ledger))
    if "RADAR_RESERVATION" in os.environ:
        gemini = Gemini({"count":0}, lambda: None)
        gemini.limit = int(os.environ["RADAR_RESERVATION"]) if os.getenv("RADAR_RESERVED_DAY") == day else 0
    graduation = os.getenv("GRADUATION_MONTH") or "2027-06"
    returning = os.getenv("RETURNING_AFTER_SUMMER", "false").lower() == "true"
    profile = stable(VERSION + graduation + str(returning))
    due = [j for j in jobs.values() if any(s["active"] for s in j["sources"].values()) and
           (j.get("dirty") or clock-j["checked"] >= (86400 if j.get("error") or j.get("aiRetry") else 7*86400) or (j.get("description") and j.get("profile") != profile))]
    due.sort(key=lambda j: (j.get("dirty", False), j.get("changed","") if j.get("dirty") else "", j["posted"] if j.get("dirty") else "", -j["checked"]), reverse=True)
    # Reserve some capacity for rechecks even while the initial queue is large.
    aging = sorted((j for j in due if j["checked"] and not j.get("dirty")), key=lambda j:j["checked"])[:batch//5]
    # Give both sources an opportunity when a new collection or backlog arrives.
    pools = [[j for j in due if j["url"].startswith("https://www.intern-list.com/") == intern] for intern in (False, True)]
    reserved = [*pools[0][:batch//3], *pools[1][:batch//6]]
    queue = list({j["id"]:j for j in [*aging, *reserved, *due]}.values())[:batch]
    failed = 0
    for j in queue:
        try:
            if j.get("description") and j.get("profile") != profile and not j.get("dirty") and not j.get("error") and clock-j["checked"] < 7*86400:
                details = {k:j.get(k,"") for k in ("description","end","start","application")}
            else:
                browser = os.getenv("RADAR_BROWSER") == "1"
                try:
                    details = extract(client, j["url"], browser)
                except AccessError as exc:
                    if str(exc) != "Original employer link unavailable" or urlsplit(j["url"]).hostname != "www.intern-list.com":
                        raise
                    details = recover_overlap(client, j, jobs.values(), browser)
            context = " ".join([j["title"], j["terms"], "end="+str(details.get("end", ""))])
            signature = stable(details["description"] + profile + context)
            if signature != j.get("signature") or j.get("error") or j.get("aiRetry"):
                result = analyze(details["description"], context, graduation, returning)
                j["aiRetry"] = bool(gemini.key and result["status"] == "Needs Review" and not gemini.refine(result, details["description"], context, graduation, returning))
                j["analysis"] = result
            for k, value in details.items():
                if value:
                    j[k] = value
            j.update(signature=signature, profile=profile, closed=False, error="")
        except Closed:
            j.update(closed=True, error="")
        except Exception as exc:
            failed += 1
            j["error"] = type(exc).__name__
            # Keep the last verified evidence in history when a recheck fails.
            if j["analysis"]["status"] != "Unable to Verify":
                j["lastVerified"] = j["analysis"]
            j["analysis"] = analyze("")
            if isinstance(exc, AccessError):
                j["analysis"]["explanation"] = str(exc) + "."
        j.update(checked=clock, dirty=False)
    deduplicate(jobs)
    state["run"] = dict(time=stamp, sources=total, errors=errors, checked=len(queue), failed=failed, queued=max(0,len(due)-len(queue)))
    if len(total) == 2:
        state["lastSuccess"] = stamp
    state["history"] = (state.get("history", []) + [state["run"]])[-96:]
    persist(state)
    publish(state)
    print(json.dumps(state["run"]))
    return bool(total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", type=int, default=int(os.getenv("BATCH_SIZE") or 40))
    args = parser.parse_args()
    with writer_lock():
        raise SystemExit(0 if run(min(150,max(1,args.batch))) else 1)

