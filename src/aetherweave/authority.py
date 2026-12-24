"""Commit policy for game writers. The adapter is chosen at build time."""
from __future__ import annotations

from ._authority_profile import PROFILE, invoke

YEAR_ACTIONS = frozenset({"play_one_year", "play_planned_year"})
SAME_YEAR = frozenset({"continue_as_heir", "choose_legacy", "answer_family_offer",
                       "relationship_interact", "ambient_transition", "shared_ambition_propose", "shared_ambition_decide", "relationship_journey_decide", "npc_agency_enable", "living_moment_decide", "life_action_decide"})
SWITCH = frozenset({"new_life", "resume_life"})


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def _decide(mode: str, args: tuple[int, ...], expected: tuple[int, ...]) -> tuple[int, ...]:
    if PROFILE == "python-v1":
        return expected
    if PROFILE not in {"linux-m1-v1", "wasm-m1-v1"}:
        raise RuntimeError("Unrecognized authority profile")
    result = invoke(mode, *args)
    if result != expected or not all(type(n) is int for n in result):
        raise RuntimeError("Kernel response does not match the transition contract")
    return result


def session(action: str, year: int, revision: int, target: int = 0) -> tuple[int, int]:
    """One active session, including genesis and switching to another timeline."""
    require(all(type(n) is int for n in (year, revision, target)), "Invalid session counter")
    if action == "start_life":
        require((year, revision, target) == (0, 0, 0), "Genesis needs an empty session")
        return _decide("start", (0, 0, 0), (2000, 1))
    require(1800 <= year <= 5000 and 1 <= revision < 1000, "Session limit reached")
    if action == "resume_life":
        require(1800 <= target <= 5000, "Invalid paused year")
        kind, next_year = "resume", target
    else:
        require(target == 0, "Unexpected target year")
        if action in YEAR_ACTIONS:
            require(year < 5000, "Year limit reached")
            kind, next_year = "year", year + 1
        elif action in SAME_YEAR:
            kind, next_year = "same", year
        elif action == "new_life":
            kind, next_year = "new", 2000
        else:
            raise ValueError("Unclassified operation")
    return _decide(kind, (year, revision, target), (next_year, revision + 1))


def local(year: int, *, annual: bool) -> int:
    """Local revisions remain digests. Never model them as session counters."""
    require(type(year) is int and type(annual) is bool and
            1800 <= year <= 5000 - int(annual), "Invalid local clock")
    return _decide("tick" if annual else "hold", (year, 0, 0), (year + int(annual), 0))[0]


def collect(clock: int, now: int, seq: int, skipped: int) -> tuple[int, int, int, int]:
    cap = 4_102_444_800
    require(all(type(x) is int for x in (clock, now, seq, skipped)) and
            0 <= clock <= now <= cap and 0 <= seq <= 1_000_000 and 0 <= skipped <= cap,
            "Invalid ambient counters")
    slots = (now - clock) // 14_400
    count = min(slots, 4)
    require(count > 0, "No new ambient interval")
    require(seq <= 1_000_000 - count, "Ambient cursor exhausted")
    return _decide("collect", (clock, now, seq, skipped),
                   (clock + slots * 14_400, seq + count,
                    min(cap, skipped + slots - count), count))


MAX_MONEY_CENTS = 1_000_000_000_000


def _money_values(*values: int) -> None:
    require(all(type(n) is int and 0 <= n <= MAX_MONEY_CENTS for n in values),
            "Money must be bounded integer cents")


def money_post(old: int, credit: int, debit: int) -> int:
    """One explicit external posting; no netting, underflow, overflow or rounding."""
    _money_values(old, credit, debit)
    require(credit == 0 or debit == 0, "Post credits and debits separately")
    require(debit <= old and credit <= MAX_MONEY_CENTS - old,
            "Posting exceeds account bounds")
    return _decide("money_post", (old, credit, debit), (old + credit - debit, 0))[0]


def money_transfer(old_donor: int, old_recipient: int, amount: int) -> tuple[int, int]:
    """Internal movement, an exact conserved pair of fictional cent balances."""
    _money_values(old_donor, old_recipient, amount)
    require(amount > 0 and amount <= old_donor and amount <= MAX_MONEY_CENTS - old_recipient,
            "Transfer exceeds account bounds")
    return _decide("money_transfer", (old_donor, old_recipient, amount),
                   (old_donor - amount, old_recipient + amount))


def consumer_borrow(old_debt: int, deficit: int) -> tuple[int, int]:
    """One annual consumer-credit award: no new borrowing above $30,000 debt."""
    _money_values(old_debt, deficit)
    amount = min(deficit, 1_200_000, max(0, 3_000_000 - old_debt))
    return _decide("money_borrow", (old_debt, deficit, 0),
                   (old_debt + amount, amount))


def world(before, after, action: str, *, heir: str | None = None) -> None:
    """Check final root, including the outer plan's late receipt and history."""
    require(action in YEAR_ACTIONS | SAME_YEAR, "Unclassified world change")
    expected = local(before.current_year, annual=action in YEAR_ACTIONS)
    require(type(after.current_year) is int and after.current_year == expected and before.seed == after.seed,
            "Unexpected year or world change")
    require(after.event_log[:len(before.event_log)] == before.event_log,
            "Changed existing event history")
    if action == "continue_as_heir":
        require(heir is not None and before.protagonist().death_year is not None
                and after.protagonist_id == heir and before.protagonist_id != heir
                and heir in before.characters and before.characters[heir].death_year is None
                and after.protagonist().death_year is None and after.protagonist().is_protagonist
                and not after.characters[before.protagonist_id].is_protagonist
                and after.characters[before.protagonist_id].death_year == before.protagonist().death_year
                and before.event_log == after.event_log and before.graph == after.graph
                and before.characters.keys() == after.characters.keys(),
                "Invalid succession")
    else:
        require(after.protagonist_id == before.protagonist_id, "Unexpected actor change")
    if action in YEAR_ACTIONS:
        require(before.protagonist().death_year is None and
                after.protagonist().death_year in (None, before.current_year),
                "Invalid annual life boundary")


def seal(world) -> None:
    """Bind a native approval to the exact game payload. No persisted field."""
    if PROFILE == "linux-m1-v1":
        import hashlib
        world._local_authorization = hashlib.sha256(world.model_dump_json().encode()).hexdigest()


def snapshot(old, new) -> None:
    """Enforce local time and identity even at the low-level snapshot sink.

    The unversioned Python storage API also supports same-year fixture edits.
    Multiple unsaved TUI years must have an unbroken Director sequence.
    """
    if PROFILE == "linux-m1-v1":
        import hashlib
        require(new._local_authorization == hashlib.sha256(new.model_dump_json().encode()).hexdigest(),
                "No approval for this exact snapshot")
    if old is None:
        local(new.current_year, annual=False)
        return
    require(old.seed == new.seed and old.protagonist_id == new.protagonist_id,
            "Cannot replace an existing life with a different life")
    if new.current_year == old.current_year:
        local(old.current_year, annual=False)
        return
    if new.current_year == old.current_year + 1:
        require(local(old.current_year, annual=True) == new.current_year, "Invalid local year")
    else:
        require(new.current_year > old.current_year and
                new._local_year_span == (old.current_year, new.current_year),
                "No validated sequence of local years")
        local(new.current_year, annual=False)
    require(old.protagonist().death_year is None and
            new.event_log[:len(old.event_log)] == old.event_log, "Invalid local history")
