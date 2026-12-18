import os
import statistics
import time
from pathlib import Path

import psycopg
from psycopg_pool import ConnectionPool


ROOT = Path(__file__).resolve().parents[1]


def load_database_url() -> str:
    env_file = ROOT / "backend" / ".env"
    values = {}
    if env_file.exists():
        for raw in env_file.read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return os.environ.get("DATABASE_URL") or values.get("DATABASE_URL") or os.environ["DATABASE_URL"]


url = load_database_url()

with psycopg.connect(url) as c:
    start = time.perf_counter()
    c.execute("SELECT 1")
    first_ms = (time.perf_counter() - start) * 1000

samples = []
for _ in range(20):
    start = time.perf_counter()
    with psycopg.connect(url) as c:
        c.execute("SELECT 1")
    samples.append((time.perf_counter() - start) * 1000)

pool = ConnectionPool(url, min_size=1, max_size=10, open=False,
                      kwargs={"prepare_threshold": None})
pool.open(wait=True, timeout=15)
try:
    warm = []
    for _ in range(10):
        start = time.perf_counter()
        with pool.connection() as c:
            c.execute("SELECT 1")
        warm.append((time.perf_counter() - start) * 1000)
finally:
    pool.close()

print(f"first_select_ms={first_ms:.2f}")
print("direct_20_samples_ms=" + ",".join(f"{x:.2f}" for x in samples))
print(f"direct_min_ms={min(samples):.2f}")
print(f"direct_median_ms={statistics.median(samples):.2f}")
print(f"direct_max_ms={max(samples):.2f}")
print("pooled_10_samples_ms=" + ",".join(f"{x:.2f}" for x in warm))
print(f"pooled_min_ms={min(warm):.2f}")
print(f"pooled_median_ms={statistics.median(warm):.2f}")
print(f"pooled_max_ms={max(warm):.2f}")
