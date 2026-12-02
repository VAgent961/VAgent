"""Hamsa credit ledger + budget guard (credits_ledger.json, keyed by YYYY-MM). Every spend is reserved BEFORE the API call."""
import calendar, fcntl, json, math, os
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
CFG = json.loads((HERE / "config.json").read_text())["credits"]
PATH = HERE / "credits_ledger.json"

class Blocked(Exception):
    pass

def now():
    return datetime.now(ZoneInfo(CFG["timezone"]))

def estimate(text):
    """Credits a script will probably cost (slow reading speed + safety factor, rounded up to 0.1)."""
    seconds = len(text.split()) / CFG["words_per_second"]
    return math.ceil(seconds / 60 * CFG["per_minute"] * CFG["safety_factor"] * 10) / 10

@contextmanager
def book(path=PATH):
    with open(Path(path).with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = json.loads(Path(path).read_text()) if Path(path).exists() else {}  # a corrupt file raises: never reset spend
        yield data
        tmp = Path(path).with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1))
        os.replace(tmp, path)

def status(data, when):
    entries = data.get(when.strftime("%Y-%m"), [])
    spent = sum(e["credits"] for e in entries)
    today = sum(e["credits"] for e in entries if e["at"][:10] == when.date().isoformat())
    days_left = calendar.monthrange(when.year, when.month)[1] - when.day + 1
    remaining = CFG["monthly_cap"] - spent
    # allowance is fixed at the start of the day: what was left then, spread over the days left
    return {"month": when.strftime("%Y-%m"), "spent": round(spent, 3), "remaining": round(remaining, 3), "today": round(today, 3),
            "daily_allowance": round((remaining + today) / days_left, 3), "days_left": days_left}

def check(data, reel, cost, when):
    s = status(data, when)
    week = when.isocalendar()[:2]
    taken = [e["reel"] for m in data.values() for e in m if datetime.fromisoformat(e["at"]).isocalendar()[:2] == week]
    first = {}  # reel -> day of its first voice call
    for e in sorted((e for m in data.values() for e in m), key=lambda e: e["at"]):
        first.setdefault(e["reel"], e["at"][:10])
    if cost > CFG["per_run_max"]:
        raise Blocked(f"one run needs {cost} credits, limit is {CFG['per_run_max']}")
    if s["spent"] + cost > CFG["monthly_cap"]:
        raise Blocked(f"monthly cap: {s['spent']} + {cost} > {CFG['monthly_cap']} (the rest of {CFG['plan_per_month']} is the reserve)")
    if s["today"] + cost > s["daily_allowance"]:
        raise Blocked(f"daily pace: {s['today']} + {cost} > {s['daily_allowance']} credits for today")
    if taken.count(reel) >= CFG["takes_per_reel_per_week"]:
        raise Blocked(f"weekly pace: {reel} was already voiced {taken.count(reel)} times this week")
    new_today = [r for r, d in first.items() if d == when.date().isoformat()]
    if reel not in first and len(new_today) >= CFG["reels_per_day"]:
        raise Blocked(f"daily cadence: {', '.join(new_today)} already voiced today ({CFG['reels_per_day']} new reel a day)")

def reserve(reel, cost, path=PATH, when=None):
    when = when or now()
    with book(path) as data:
        check(data, reel, cost, when)
        entries = data.setdefault(when.strftime("%Y-%m"), [])
        entries.append({"id": f"{reel}@{when.isoformat()}", "reel": reel, "at": when.isoformat(), "credits": cost, "state": "reserved"})
        return entries[-1]["id"]

def release(entry, path=PATH):
    """Only for a request Hamsa refused outright (bad key, scope or input): nothing was generated."""
    with book(path) as data:
        for m in data.values(): m[:] = [e for e in m if e["id"] != entry]

def recorded(entry, job, charged=None, path=PATH):
    """Hamsa made the audio: keep its job id on the reservation, before any download can fail."""
    with book(path) as data:
        for e in (e for m in data.values() for e in m if e["id"] == entry): e.update(state="synthesized", job=job, hamsa_total_cost=charged)

def settle(entry, seconds, charged=None, job=None, path=PATH):
    """Replace the estimate with the cost of the audio really made. Failed calls are never settled, so they stay charged."""
    with book(path) as data:
        for e in (e for m in data.values() for e in m if e["id"] == entry):
            computed = round(seconds / 60 * CFG["per_minute"], 3)  # the higher of Hamsa's charge and our own sum is counted
            e.update(credits=max(computed, charged or 0), computed=computed, hamsa_total_cost=charged, job=job, seconds=round(seconds, 2), state="spent")
