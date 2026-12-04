"""Reserve daily capacity before a CI run. A canceled run can only waste its reservation."""
import os
from pathlib import Path
from .eligibility import now
from .pipeline import read, save


def reserve(path, day, limit, maximum):
    ledger = read(path, {})
    used = ledger.get("count", 0) if ledger.get("day") == day else 0
    available = min(maximum, max(0, limit-used))
    if available:
        save(path, {"day":day, "count":used+available})
    return available


if __name__ == "__main__":
    limit = min(100, max(0, int(os.getenv("DAILY_AI_LIMIT") or 0)))
    day = now()[:10]
    cap = reserve(Path("data/quota.json"), day, limit, min(10,limit)) if os.getenv("GEMINI_API_KEY") and os.getenv("GOOGLE_ACCESS_TOKEN") else 0
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf8") as out:
        out.write(f"RADAR_RESERVATION={cap}\nRADAR_RESERVED_DAY={day}\n")

