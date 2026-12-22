"""Unit tests for the signed tombstone + life dossier (synthesis #7)."""
from __future__ import annotations

import copy

import pytest

from aetherweave.exporters.tombstone import (
    TombstoneError,
    build_tombstone,
    verify_tombstone,
)
from aetherweave.simulation import create_initial_world, default_director


def _dead_world(seed: int = 20260603):
    w = create_initial_world(seed=seed)
    d = default_director(w)
    for _ in range(120):
        r = d.run_year()
        if r.death_occurred:
            break
    assert w.protagonist().death_year is not None, "protagonist did not die in 120 ticks"
    return w


def test_build_requires_dead_protagonist() -> None:
    w = create_initial_world(seed=1)
    with pytest.raises(TombstoneError):
        build_tombstone(w, life_id="x")


def test_tombstone_has_full_dossier() -> None:
    w = _dead_world()
    ts = build_tombstone(w, life_id="life_x")
    p = ts["payload"]
    assert p["name"]
    assert p["lifespan_years"] == p["death_year"] - p["birth_year"]
    assert p["cause"]
    assert isinstance(p["ribbons"], list)
    assert "final_stats" in p and "net_worth" in p["final_stats"]
    assert "lineage" in p and len(p["lineage"]["ancestors"]) == 8
    assert p["epitaph"]
    assert ts["fingerprint"] and ts["signature"]
    assert ts["algorithm"] == "sha256+hmac-sha256"


def test_genuine_tombstone_verifies() -> None:
    w = _dead_world()
    ts = build_tombstone(w, life_id="life_x")
    v = verify_tombstone(ts)
    assert v["valid"] is True
    assert v["name"] == ts["payload"]["name"]


def test_tombstone_is_deterministic() -> None:
    a = build_tombstone(_dead_world(seed=777), life_id="L")
    b = build_tombstone(_dead_world(seed=777), life_id="L")
    assert a["fingerprint"] == b["fingerprint"]
    assert a["signature"] == b["signature"]
    assert a["payload"] == b["payload"]


def test_payload_tamper_is_detected() -> None:
    ts = build_tombstone(_dead_world(), life_id="life_x")
    for field, value in [
        ("lifespan_years", 999),
        ("name", "Imposter"),
        ("epitaph", "fake glory"),
    ]:
        tampered = copy.deepcopy(ts)
        tampered["payload"][field] = value
        v = verify_tombstone(tampered)
        assert v["valid"] is False
        assert any("fingerprint" in r for r in v["reasons"])


def test_ribbon_tamper_is_detected() -> None:
    ts = build_tombstone(_dead_world(), life_id="life_x")
    tampered = copy.deepcopy(ts)
    tampered["payload"]["ribbons"] = tampered["payload"]["ribbons"] + ["fabricated_ribbon"]
    assert verify_tombstone(tampered)["valid"] is False


def test_forged_signature_is_rejected() -> None:
    ts = build_tombstone(_dead_world(), life_id="life_x")
    forged = copy.deepcopy(ts)
    forged["signature"] = "00" * 32
    v = verify_tombstone(forged)
    assert v["valid"] is False
    assert any("signature" in r for r in v["reasons"])


def test_fingerprint_swap_without_resign_is_rejected() -> None:
    """Replacing the fingerprint with the hash of altered content but
    leaving the old signature must fail the signature check."""
    ts = build_tombstone(_dead_world(), life_id="life_x")
    import hashlib, json
    altered_payload = copy.deepcopy(ts["payload"])
    altered_payload["lifespan_years"] = 1
    new_fp = hashlib.sha256(
        json.dumps(altered_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()
    forged = {"payload": altered_payload, "fingerprint": new_fp, "signature": ts["signature"]}
    v = verify_tombstone(forged)
    assert v["valid"] is False


def test_verify_handles_malformed_blobs() -> None:
    assert verify_tombstone({})["valid"] is False
    assert verify_tombstone({"payload": {}})["valid"] is False
    assert verify_tombstone("not a dict")["valid"] is False  # type: ignore[arg-type]


def test_lineage_carried_into_tombstone() -> None:
    w = _dead_world(seed=3)  # known old-blood seed
    ts = build_tombstone(w, life_id="L")
    assert ts["payload"]["lineage"]["lineage_notability"] > 0.0
    assert ts["payload"]["lineage"]["founding_year"] is not None
