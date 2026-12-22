"""Regression: same caller-provided seed must produce byte-identical
simulation output across processes, even when PYTHONHASHSEED differs.

Before fix(rng), make_rng mixed `hash(category)` into the per-category
sub-seed, which Python randomizes per-process via PYTHONHASHSEED — so
seed=N in two different processes silently produced different RNG
streams. After the fix, category mixing uses zlib.crc32, which is
stable across processes and Python versions.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

_SCRIPT = """
from __future__ import annotations
import json, sys
from aetherweave.simulation import run_years

seed = int(sys.argv[1])
years = int(sys.argv[2])
results = run_years(years, seed=seed)
print(json.dumps([r.narrative for r in results], ensure_ascii=False))
"""


def _run(seed: int, years: int, python_hash_seed: str) -> list[str]:
    env = {**os.environ, "PYTHONHASHSEED": python_hash_seed}
    proc = subprocess.run(
        [sys.executable, "-c", _SCRIPT, str(seed), str(years)],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return json.loads(proc.stdout)


@pytest.mark.integration
def test_rng_same_seed_byte_identical_across_processes():
    # Two fresh subprocesses with DIFFERENT PYTHONHASHSEEDs — would have
    # produced different narratives before the rng fix.
    a = _run(seed=4242, years=20, python_hash_seed="1")
    b = _run(seed=4242, years=20, python_hash_seed="999999")
    assert a == b, "narratives diverge across processes with same explicit seed"


@pytest.mark.integration
def test_rng_different_seed_diverges_across_processes():
    # Sanity: the cross-process test above is meaningful only if different
    # seeds still produce different output. Don't pin PYTHONHASHSEED to the
    # same value here — that would only assert intra-process determinism.
    a = _run(seed=4242, years=20, python_hash_seed="1")
    b = _run(seed=9999, years=20, python_hash_seed="1")
    assert a != b, "different seeds produced identical narratives — RNG not seed-sensitive"
