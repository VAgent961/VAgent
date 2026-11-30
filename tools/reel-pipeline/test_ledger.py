"""`python3 test_ledger.py`: the guard blocks every overspend path (no network, temp ledger)."""
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import ledger as L

def blocked(*a):
    try: L.reserve(*a); return False
    except L.Blocked: return True

path = Path(tempfile.mkdtemp()) / "l.json"
day = datetime(2026, 12, 1, 12, tzinfo=ZoneInfo("Asia/Beirut"))
assert blocked("big", 2.5, path, day), "per run"
e = L.reserve("a", 1.0, path, day)
assert blocked("b", 1.0, path, day), "daily pace on day 1 (35/31)"
L.settle(e, 21, path=path)
assert L.status(__import__("json").loads(path.read_text()), day)["spent"] == 0.7
assert not blocked("b", 0.8, path, day + timedelta(days=1))
assert blocked("c", 0.5, path, day + timedelta(days=1)), "one new reel a day"
L.reserve("a", 0.5, path, day + timedelta(days=3))
assert blocked("a", 0.5, path, day + timedelta(days=4)), "one redo per reel per week"
with L.book(path) as d: d["2026-12"].append({"id": "x", "reel": "a", "at": day.isoformat(), "credits": 33.0})
assert blocked("d", 1.0, path, datetime(2026, 12, 31, 12, tzinfo=day.tzinfo)), "monthly cap keeps the reserve"
assert not blocked("e", 1.0, path, datetime(2027, 1, 4, 12, tzinfo=day.tzinfo)), "new month"
x = L.reserve("g", 0.1, path, datetime(2027, 2, 1, 12, tzinfo=day.tzinfo)); L.release(x, path)
assert not __import__("json").loads(path.read_text())["2027-02"], "refused request released"
path.write_text("{broken")
try: L.reserve("f", 0.1, path, day); raise SystemExit("corrupt ledger accepted")
except ValueError: pass
month = Path(tempfile.mkdtemp()) / "m.json"  # a full month at 1 reel a day, worst-case estimate, never blocks
for n in range(31): L.reserve(f"r{n}", 0.7, month, day + timedelta(days=n))
used = L.status(__import__("json").loads(month.read_text()), day + timedelta(days=30))["spent"]
assert used <= 35 and L.CFG["plan_per_month"] - L.CFG["monthly_cap"] == 15, used
print("ledger guard ok; 31 reels =", used, "credits worst case")
