"""Disposable, two-client MCP tests for switching fictional lives."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from continuity import MAX_PAUSED, SessionStore
from test_continuity import client


async def check(path: Path) -> None:
    async with client(path) as a, client(path) as b:
        await a("new_life", error=True, revision=1)
        original = await a("start_life", seed=999999)
        store = SessionStore(str(path))
        with store.session() as state:
            snapshot = state.model_dump()
        for invalid in (-1, 1000000, 999999):
            await a("new_life", error=True, revision=1, seed=invalid)
        assert original == await b("show_life_card")
        results = await asyncio.gather(a("new_life", revision=1),
                                       b("new_life", revision=1), return_exceptions=True)
        assert sum(isinstance(r, dict) for r in results) == 1
        assert sum(isinstance(r, AssertionError) and "out of date" in str(r)
                   for r in results) == 1
        fresh = await a("show_life_card")
        assert fresh["revision"] == 2 and fresh["paused"][0]["slot"] == 1
        with store.session() as state:
            assert state.world.seed == 0 and state.paused[1].model_dump() == snapshot
        await b("play_one_year", error=True, revision=1, choice_id="drift")
        await b("resume_life", error=True, revision=2, slot=2)
    async with client(path) as c:
        assert fresh == await c("start_life")
        back = await c("resume_life", revision=2, slot=1)
        assert back["revision"] == 3 and back["paused"][0]["name"] == fresh["name"]
        with store.session() as state:
            assert state.model_dump() == dict(snapshot, revision=3)
        for revision in range(3, MAX_PAUSED + 2):
            card = await c("new_life", revision=revision)
        assert len(card["paused"]) == MAX_PAUSED and not card["can_start_new"]
        await c("new_life", error=True, revision=card["revision"])
        assert await c("show_life_card") == card
        swapped = await c("resume_life", revision=card["revision"], slot=2)
        assert swapped["name"] == fresh["name"]
        with patch("continuity.MAX_BYTES", 1):
            try:
                with store.session(write=True) as state:
                    state.story = "must roll back"
            except ValueError as exc:
                assert "size limit" in str(exc)
            else:
                raise AssertionError("oversize write accepted")
        assert await c("show_life_card") == swapped
    print("PASS: race, replay, restart, full snapshot, capacity, swap and rollback")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        asyncio.run(check(Path(folder) / "test.sqlite"))
