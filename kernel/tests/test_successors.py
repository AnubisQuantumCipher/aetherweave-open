"""Black-box successor tests. The oracle does not import game code."""
from collections import Counter
from itertools import product
from pathlib import Path
import subprocess

exe = Path(__file__).resolve().parents[1] / "bin/authority_check"
totals = Counter()
lo, hi = -(2**63), 2**63-1
cap = 4102444800


def check(expected, *args):
    p = subprocess.run([str(exe), *map(str, args)], env={}, capture_output=True,
                       text=True, timeout=3)
    wanted = (1, "DENY\n") if expected is None else (
        0, "M0 " + " ".join(map(str, expected)) + "\n")
    assert (p.returncode, p.stdout) == wanted and not p.stderr, (args, p, wanted)
    totals[(args[0], expected is not None)] += 1


for op, y, r, target in product(
        ["start", "new", "resume", "year", "same", "tick", "hold"],
        [lo, -1, 0, 1799, 1800, 2000, 4999, 5000, 5001, hi],
        [lo, -1, 0, 1, 999, 1000, 1001, hi],
        [lo, 0, 1799, 1800, 2050, 5000, 5001, hi]):
    result = None
    if op == "start" and (y, r, target) == (0, 0, 0):
        result = (2000, 1)
    elif y in range(1800, 5001):
        if op in ("tick", "hold") and (r, target) == (0, 0):
            result = (y + int(op == "tick"), 0)
        elif r in range(1, 1000):
            if op == "resume" and target in range(1800, 5001):
                result = (target, r + 1)
            elif not target and op in ("year", "same", "new"):
                result = ({"new": 2000, "year": y + 1, "same": y}[op], r + 1)
        if result and result[0] > 5000:
            result = None
    check(result, op, y, r, target)
for clock, now, seq, skipped in product(
        [lo, -1, 0, 1, cap-14400, cap, hi],
        [lo, -1, 0, 14399, 14400, 14401, 57600, 72001, cap, cap+1, hi],
        [lo, -1, 0, 999996, 999999, 1000000, 1000001, hi],
        [lo, -1, 0, cap-1, cap, cap+1, hi]):
    result = None
    if 0 <= clock <= now <= cap and 0 <= skipped <= cap and seq >= 0:
        slots, remainder = divmod(now-clock, 14400)
        delivered = min(slots, 4)
        if delivered and seq + delivered <= 1000000:
            result = (now-remainder, seq+delivered,
                      min(cap, skipped+max(slots-4, 0)), delivered)
    check(result, "collect", clock, now, seq, skipped)
for bad in ["", " 1", "1 ", "01", "+1", "1.0", "1E0", "1_0", "16#1#", hi+1, lo-1]:
    check(None, "year", 2000, bad, 0)
check(None, "unknown", 2000, 1, 0)
assert all(totals[(op, allow)] for op in
           ("start", "new", "resume", "year", "same", "tick", "hold", "collect")
           for allow in [True, False])
print("PASS", sum(totals.values()), "successors, counter boundaries and malformed requests")
print(totals)
