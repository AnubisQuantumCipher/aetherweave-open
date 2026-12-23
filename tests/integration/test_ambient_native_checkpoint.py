"""Exercise real Python checkpoint boundaries with disposable fictional worlds."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "integrations/chatgpt"))
sys.path.insert(0, str(ROOT / "integrations/sites/native/source"))
import engine_case as native
from aetherweave.simulation.ambient_life import INTERVAL


def run(previous, action, **args):
    cp = previous["checkpoint"] if previous else None
    revision = previous["card"]["revision"] if previous else 0
    return native.apply({"job_id": f"synthetic-{revision}-{action}",
                         "action": action, "args": args, "base_revision": revision,
                         "checkpoint": cp, "checkpoint_sha256":
                         hashlib.sha256(cp.encode()).hexdigest() if cp else None})


def active(result):
    return json.loads(json.loads(result["checkpoint"])["active"])


def test_native_checkpoint_and_portability():
    life = run(None, "start_life", seed=42)
    assert "ambient" not in active(life)
    assert native.inspect(life["checkpoint"], operation="ambient_status")["enabled"] is False
    enabled = run(life, "ambient_transition", revision=1, mode="enable", authoritative_now=10)
    current = run(enabled, "ambient_transition", revision=2, mode="collect",
                  authoritative_now=10 + INTERVAL)
    assert current["card"]["revision"] == 3
    assert current["card"]["year"] == life["card"]["year"]
    assert active(current)["world"] == active(life)["world"]
    assert native.validate_portable(current["checkpoint"], 3)["revision"] == 3
    assert native.inspect(current["checkpoint"], operation="ambient_status", args={"after": 0})["cursor"] == 1
    with pytest.raises(ValueError):
        run(current, "ambient_transition", revision=2, mode="collect", authoritative_now=10 + 2*INTERVAL)
    with pytest.raises(ValueError):
        run(current, "ambient_transition", revision=3, mode="collect", authoritative_now=10 + INTERVAL)


def test_switch_archives_ambient_and_never_catches_up_paused():
    life = run(None, "start_life", seed=42)
    enabled = run(life, "ambient_transition", revision=1, mode="enable", authoritative_now=0)
    other = run(enabled, "new_life", revision=2, seed=43)
    assert "ambient" not in active(other)
    assert native.validate_portable(other["checkpoint"], 3)["revision"] == 3
    back = run(other, "resume_life", revision=3, slot=2)
    assert not active(back)["ambient"]["enabled"]
    with pytest.raises(ValueError):
        run(back, "ambient_transition", revision=4, mode="collect", authoritative_now=100*INTERVAL)


def test_annual_turn_does_not_silently_age_again():
    life = run(None, "start_life", seed=42)
    enabled = run(life, "ambient_transition", revision=1, mode="enable", authoritative_now=0)
    year = run(enabled, "play_one_year", revision=2, choice_id="family")
    assert year["card"]["year"] == life["card"]["year"] + 1
    assert not native.inspect(year["checkpoint"], operation="ambient_status")["enabled"]
    with pytest.raises(ValueError):
        run(year, "ambient_transition", revision=3, mode="collect", authoritative_now=INTERVAL)
