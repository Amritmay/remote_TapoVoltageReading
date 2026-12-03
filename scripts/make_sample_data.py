"""Generate realistic-looking sample data so the page can be previewed without the plug.

Usage: python3 scripts/make_sample_data.py   (overwrites docs/data/readings.json)
The file is marked "sample": true; the collector replaces it on its first real reading.
"""
import json
import math
import random
import time
from pathlib import Path

INTERVAL = 300
DAYS = 30
random.seed(7)

now = int(time.time()) // INTERVAL * INTERVAL
start = now - DAYS * 86400
rows = []
load = 0.0
for t in range(start, now + 1, INTERVAL):
    # A ~10-hour gap where the "laptop slept", to show how gaps render
    if now - 9 * 86400 < t < now - 9 * 86400 + 10 * 3600:
        continue
    hour = (t / 3600 + 5.5) % 24  # IST
    # Mains sags in the evening peak (18-23h) and rises late at night
    daily = 5 * math.cos((hour - 3) / 24 * 2 * math.pi) - 4 * math.exp(-((hour - 20.5) ** 2) / 4)
    v = 231 + daily + random.gauss(0, 1.1)
    if random.random() < 0.004:  # occasional dip
        v -= random.uniform(8, 18)
    # Room load: fan/laptop/charger pattern
    target = 0 if 2 <= hour < 7 else (60 if 9 <= hour < 18 else 110)
    load += (target - load) * 0.3 + random.gauss(0, 6)
    p = max(0.0, load)
    rows.append([t, round(v, 2), round(p / v, 3), round(p, 2)])

out = Path(__file__).resolve().parent.parent / "docs" / "data" / "readings.json"
out.write_text(json.dumps({
    "sample": True,
    "fields": ["t", "voltage", "current", "power"],
    "interval_s": INTERVAL,
    "updated": now,
    "rows": rows,
}, separators=(",", ":")))
print(f"Wrote {len(rows)} sample rows to {out}")
