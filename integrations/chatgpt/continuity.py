"""Private saved life and evidence-backed fictional family callback."""

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_serializer

from aetherweave.models import Event, WorldState
from aetherweave.simulation.ambient_life import AmbientState

from legacy import Legacy


class Favor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cause: int = Field(ge=0)
    heir_id: str
    sibling_id: str
    ready_year: int
    cents: int = Field(gt=0, le=30_000)
    offered: bool = False


MAX_PAUSED = 8
MAX_BYTES = 32 * 1024 * 1024


class Life(BaseModel):
    model_config = ConfigDict(extra="forbid")
    world: WorldState | None = None
    revision: int = Field(default=0, ge=0, le=1000)
    story: str = ""
    legacy: Legacy | None = None
    favor: Favor | None = None
    ambient: AmbientState | None = None

    @model_serializer(mode="wrap")
    def omit_disabled_legacy_field(self, handler):
        result = handler(self)
        if self.ambient is None:
            result.pop("ambient", None)
        return result


class Paused(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lives: dict[int, Life] = Field(max_length=MAX_PAUSED)


class Session(Life):
    # Separate row keeps the original active save readable by older clients.
    paused: dict[int, Life] = Field(default_factory=dict, max_length=MAX_PAUSED, exclude=True)

    _permit: tuple[tuple[str, str], tuple[str, str]] | None = PrivateAttr(default=None)

    def consume(self, before: tuple[str, str]) -> None:
        after = self.payloads()
        if before != after and self._permit != (before, after):
            raise ValueError("Unapproved session mutation")
        self._permit = None

    def payloads(self) -> tuple[str, str]:
        payload = self.model_dump_json()
        archive = Paused(lives=self.paused).model_dump_json()
        if len(payload.encode()) + len(archive.encode()) > MAX_BYTES:
            raise ValueError("This private save has reached its size limit.")
        return payload, archive

    def switch(self, target: Life, slot: int | None = None, *, next_revision: int) -> None:
        if next_revision != self.revision + 1:
            raise ValueError("Invalid successor revision")
        if self.world is None or target.world is None or not 1 <= self.revision < 1000:
            raise ValueError("Cannot switch this life.")
        if slot is None and len(self.paused) >= MAX_PAUSED:
            raise ValueError("All saves are occupied. Resume a saved life.")
        if self.revision in self.paused:
            raise ValueError("Save revision conflict.")
        previous = Life.model_validate(self.model_dump())
        if previous.ambient is not None:
            previous.ambient = previous.ambient.model_copy(update={"enabled": False})
        if slot is not None:
            del self.paused[slot]
        self.paused[self.revision] = previous
        self.world, self.story = target.world, target.story
        self.legacy, self.favor = target.legacy, target.favor
        self.ambient = (target.ambient.model_copy(update={"enabled": False})
                        if target.ambient is not None else None)
        self.revision = next_revision


class SessionStore:
    """A local, one-player store. A transaction serializes competing clients."""

    def __init__(self, path: str):
        self.path = str(Path(path).expanduser().absolute())
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with self.session(write=True):
            pass

    @contextmanager
    def session(self, *, write: bool = False):
        db = sqlite3.connect(self.path, timeout=5.0)
        try:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if write:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS aetherweave_alpha_v1 "
                    "(id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)"
                )
            row = db.execute("SELECT data FROM aetherweave_alpha_v1 WHERE id=1").fetchone()
            state = Session.model_validate_json(row[0]) if row else Session()
            if write:
                db.execute("CREATE TABLE IF NOT EXISTS aetherweave_paused_v1 "
                           "(id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
            saved = db.execute("SELECT data FROM aetherweave_paused_v1 WHERE id=1").fetchone()
            if saved:
                state.paused = Paused.model_validate_json(saved[0]).lives
                for key, life in state.paused.items():
                    if key != life.revision or key >= state.revision or life.world is None:
                        raise ValueError("Invalid paused life.")
            before, before_archive = state.payloads() if write else (None, None)
            yield state
            if write:
                state.consume((before, before_archive))
                payload, archive = state.payloads()
                # Preserve exact stored bytes when a read/initialization or
                # an unrelated write leaves that model unchanged, even for
                # historical JSON that omits newer defaulted fields.
                if row is None or payload != before:
                    db.execute("INSERT OR REPLACE INTO aetherweave_alpha_v1 VALUES (1,?)", (payload,))
                if state.paused and (not saved or archive != before_archive):
                    db.execute("INSERT OR REPLACE INTO aetherweave_paused_v1 VALUES (1,?)", (archive,))
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()


def schedule_favor(world: WorldState, legacy: Legacy) -> Favor | None:
    if not legacy.sibling_id or legacy.share_cents <= 0:
        return None
    return Favor(cause=len(world.event_log)-1, heir_id=legacy.heir_id,
                 sibling_id=legacy.sibling_id, ready_year=world.current_year+3,
                 cents=min(30_000, legacy.share_cents // 2 or 1))


def _can_help(world: WorldState, favor: Favor) -> bool:
    sibling = world.characters.get(favor.sibling_id)
    bond = world.graph.get(favor.sibling_id, favor.heir_id)
    return bool(
        world.protagonist_id == favor.heir_id and world.protagonist().death_year is None
        and sibling is not None and sibling.death_year is None and bond is not None
        and bond.trust >= 25 and sibling.finances.liquid_savings >= 2 * favor.cents / 100
        and any(h.get("kind") == "legacy_share" for h in bond.history[-64:])
        and favor.cause < len(world.event_log)
        and world.event_log[favor.cause].origin == "rule:legacy_playtest"
        and world.event_log[favor.cause].involved[:2] == [favor.heir_id, favor.sibling_id]
    )


def _callback(world: WorldState, favor: Favor) -> Event:
    sibling = world.characters[favor.sibling_id]
    return Event(
        year=world.current_year, category="family", title="A sibling remembers",
        involved=[favor.sibling_id, favor.heir_id],
        description=f"{sibling.name} remembers the inheritance gift and offers fictional help.",
        tags=["family", "callback"], origin="rule:family_callback", cause_id=favor.cause,
    )


def callback_index(world: WorldState, favor: Favor) -> int | None:
    """Require one open callback with the writer's exact fields before display or payment."""
    if not favor.offered or not _can_help(world, favor):
        return None
    root = world.event_log[favor.cause]
    if (root.tags != ["family", "inheritance"] or root.year + 3 != favor.ready_year
            or root.title != "Legacy decision recorded" or root.category != "family"
            or not favor.ready_year <= world.current_year <= favor.ready_year + 4):
        return None
    expected = _callback(world, favor)
    index = None
    for i in range(favor.cause + 1, len(world.event_log)):
        event = world.event_log[i]
        if event.origin != "rule:family_callback" or event.cause_id != favor.cause:
            continue
        if index is not None or event != expected:
            return None
        index = i
    return index


def offer_card(world: WorldState, favor: Favor) -> dict:
    if callback_index(world, favor) is None:
        raise ValueError("That family offer is not available.")
    root = world.event_log[favor.cause]
    sibling = world.characters[favor.sibling_id]
    return {"sibling": sibling.name, "cents": favor.cents,
            "reason": {"year": root.year, "event_index": favor.cause,
                       "title": root.title, "description": root.description, "origin": root.origin},
            "choices": [{"id": "accept", "label": "Accept the help"},
                        {"id": "decline", "label": "Thank them and decline"}]}


def advance_favor(world: WorldState, favor: Favor | None) -> Favor | None:
    if favor is None or world.protagonist().death_year is not None:
        return None
    if favor.offered or world.current_year < favor.ready_year:
        return favor
    if _can_help(world, favor):
        world.event_log.append(_callback(world, favor))
        return favor.model_copy(update={"offered": True})
    return favor if world.current_year < favor.ready_year + 4 else None


def resolve_favor(world: WorldState, favor: Favor, decision: str) -> str:
    card = offer_card(world, favor)
    if decision not in {"accept", "decline"}:
        raise ValueError("Choose whether to accept or decline the fictional offer.")
    sibling = world.characters[favor.sibling_id]
    if decision == "accept":
        amount = favor.cents / 100
        sibling.finances.transfer_to(world.protagonist().finances, favor.cents, donor_id=sibling.id, recipient_id=world.protagonist_id)
        story = f"You accepted ${amount:,.2f} in fictional help from {card['sibling']}."
    else:
        story = f"You thanked {card['sibling']} and declined the fictional offer."
    world.event_log.append(Event(
        year=world.current_year, category="family", title="Family offer answered",
        description=story, involved=[favor.heir_id, favor.sibling_id],
        tags=["family", "callback"], origin="rule:family_callback", cause_id=favor.cause,
    ))
    return story
