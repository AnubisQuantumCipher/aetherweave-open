"""Directed witnesses for independent process ownership and recoverable listing."""
import multiprocessing as mp
import os
import json
from pathlib import Path
import socket
import pytest
from aetherweave.persistence import store
from aetherweave.simulation import create_initial_world


def _competing_lock(root, barrier, results, release):
    store.get_data_dir = lambda: Path(root)
    barrier.wait(10)
    try:
        holder = store.acquire_lock("race")
    except store.LifeLockedError:
        results.put("refused")
    else:
        results.put("held")
        release.wait(10)
        store.release_lock("race", holder)


def _distinct_save(root, identifier, barrier, results):
    store.get_data_dir = lambda: Path(root)
    world=create_initial_world(42)
    barrier.wait(10)
    store.save_world(world, identifier)
    results.put(identifier)


def test_two_processes_cannot_both_reclaim_one_stale_marker(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "get_data_dir", lambda: tmp_path)
    store.save_world(create_initial_world(42), "race")
    (tmp_path/"lives"/"race.lock").write_text(json.dumps(
        {"pid": 999999999, "host": socket.gethostname(), "acquired_at": 0}))
    ctx=mp.get_context("spawn")
    barrier, results, release=ctx.Barrier(2),ctx.Queue(),ctx.Event()
    workers=[ctx.Process(target=_competing_lock,args=(str(tmp_path),barrier,results,release)) for _ in range(2)]
    for worker in workers: worker.start()
    try:
        assert sorted([results.get(timeout=15),results.get(timeout=15)])==["held","refused"]
    finally:
        release.set()
        for worker in workers:
            worker.join(15)
            if worker.is_alive(): worker.terminate();worker.join(5)
    assert all(worker.exitcode==0 for worker in workers)


def test_distinct_concurrent_saves_survive_broken_legacy_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(store,"get_data_dir",lambda:tmp_path)
    store.save_world(create_initial_world(42),"first")
    manifest=tmp_path/"manifest.json"
    manifest.write_text("{broken")
    ctx=mp.get_context("spawn")
    barrier,results=ctx.Barrier(2),ctx.Queue()
    workers=[ctx.Process(target=_distinct_save,args=(str(tmp_path),key,barrier,results)) for key in ("a","b")]
    for worker in workers:worker.start()
    try:
        assert {results.get(timeout=15),results.get(timeout=15)}=={"a","b"}
    finally:
        for worker in workers:
            worker.join(15)
            if worker.is_alive():worker.terminate();worker.join(5)
    assert all(worker.exitcode==0 for worker in workers)
    assert {x["id"] for x in store.list_lives()}=={"first","a","b"}
    assert manifest.read_text()=="{broken"


def test_compare_and_swap_refuses_stale_snapshot(tmp_path,monkeypatch):
    monkeypatch.setattr(store,"get_data_dir",lambda:tmp_path)
    store.save_world(create_initial_world(42),"life")
    one,two=store.load_world("life"),store.load_world("life")
    one.current_year+=1
    store.save_world(one,"life")
    two.current_year+=2
    with pytest.raises(store.SaveError,match="Stale"):
        store.save_world(two,"life")
    assert store.load_world("life").current_year==one.current_year
    assert "_local_save_token" not in one.model_dump()


def test_interrupted_replace_preserves_old_snapshot(tmp_path,monkeypatch):
    monkeypatch.setattr(store,"get_data_dir",lambda:tmp_path)
    path=store.save_world(create_initial_world(42),"life")
    before=path.read_bytes()
    world=store.load_world("life")
    world.current_year+=1
    real_replace=os.replace
    def fail(src,dst):
        if Path(dst)==path:raise OSError("synthetic interrupted replace")
        real_replace(src,dst)
    monkeypatch.setattr(os,"replace",fail)
    with pytest.raises(store.SaveError,match="interrupted replace"):
        store.save_world(world,"life")
    assert path.read_bytes()==before
    assert len(store.list_lives())==1
    assert not list(path.parent.glob("*.tmp"))


def test_corrupt_snapshot_reported_not_hidden(tmp_path,monkeypatch):
    monkeypatch.setattr(store,"get_data_dir",lambda:tmp_path)
    path=store.save_world(create_initial_world(42),"life")
    path.write_text("{bad")
    with pytest.raises(store.SaveError,match="life"):
        store.list_lives()
    assert path.read_text()=="{bad"
    with pytest.raises(ValueError):store.load_world("../escape")

@pytest.mark.parametrize("bad", [True, False, 1.0, 2.0, "1", 0, 3])
def test_invalid_ruleset_values_refused(bad):
    from aetherweave.models import WorldState
    world=create_initial_world(42)
    payload=world.model_dump(mode="json")
    payload["schema_version"]=bad
    with pytest.raises(ValueError,match="ruleset"):
        WorldState.model_validate_json(json.dumps(payload))
