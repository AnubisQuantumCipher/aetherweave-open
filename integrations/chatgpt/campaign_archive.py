"""Player-owned immutable checkpoint segments and offline revision renewal.

This is a local archive, not an authenticated gameplay ledger or hosted mutation
endpoint. A pin obtained independently of the archive detects later replacement.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any
import uuid

# Use the actual hosted checkpoint admission law, not a second game validator.
_NATIVE = Path(__file__).resolve().parents[1] / "sites" / "native" / "source"
sys.path.insert(0, str(_NATIVE))
from history_pages import pack, unpack, PREFIX
from engine_case import _portable_json, validate_portable  # noqa: E402

MAX_ENVELOPE = 1_500_000
MAX_CHECKPOINT = 1_100_000
MAX_REVISION = 1000
ZERO = "0" * 64
FORMAT = "aetherweave-campaign-archive-v1"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(x: Any) -> bytes:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), sort_keys=True,
                      allow_nan=False).encode("utf-8")


def ordered(x: Any) -> bytes:
    """Preserve map iteration order; it may affect deterministic simulation."""
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def parse(raw: bytes) -> tuple[dict, dict, dict[int, dict]]:
    """Admit the exact portable bytes using the real engine validator."""
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_ENVELOPE:
        raise ValueError("Portable envelope size")
    e = _portable_json(raw.decode("utf-8"))
    if type(e) is not dict or set(e) != {
        "format", "version", "revision", "checkpoint", "checkpoint_sha256"
    } or e["format"] != "aetherweave-save" or type(e["version"]) is not int or e["version"] != 1:
        raise ValueError("Portable envelope schema")
    cp = e["checkpoint"]
    if type(cp) is not str or sha(cp.encode()) != e["checkpoint_sha256"]:
        raise ValueError("Checkpoint digest mismatch")
    validate_portable(cp, e["revision"])
    outer = _portable_json(unpack(cp))
    active = _portable_json(outer["active"])
    paused = {} if outer["paused"] is None else {
        int(key): life for key,life in _portable_json(outer["paused"])["lives"].items()
    }
    return e, active, paused


def worlds(active: dict, paused: dict[int,dict]) -> dict[int,dict]:
    return {life["world"]["seed"]:life["world"] for life in [active,*paused.values()]}


def compare_history(old: tuple, new: tuple) -> None:
    """Check observed event prefix, not the correctness of skipped transitions."""
    before, after = worlds(old[1],old[2]), worlds(new[1],new[2])
    if not before.keys() <= after.keys():
        raise ValueError("Previously observed world missing")
    for seed, a in before.items():
        b = after[seed]
        if b["current_year"] < a["current_year"] or b["event_log"][:len(a["event_log"])] != a["event_log"]:
            raise ValueError("Observed historical prefix changed")


def renewed(raw: bytes) -> bytes:
    """Rebase exhausted *transport revisions only*. Worlds and evidence remain.

    The exact original must be archived first by Archive.renew(). Import only
    into a fresh world incarnation. No existing owner state is changed here.
    """
    e, active, paused = parse(raw)
    if e["revision"] != MAX_REVISION:
        raise ValueError("Renewal requires revision exhaustion")
    # Never compact fictional history, world objects, or event IDs.
    active = {**active, "revision":len(paused)+1}
    rebased = {str(i):{**life,"revision":i}
               for i,(_,life) in enumerate(sorted(paused.items()),1)}
    checkpoint = ordered({
        "active":ordered(active).decode(),
        "paused":ordered({"lives":rebased}).decode() if rebased else None,
    }).decode()
    if e["checkpoint"].startswith(PREFIX):
        checkpoint = pack(checkpoint)
    envelope = ordered({
        **e, "revision":active["revision"], "checkpoint":checkpoint,
        "checkpoint_sha256":sha(checkpoint.encode()),
    })
    candidate = parse(envelope)
    # Independently compare every original life except its transport revision.
    old = parse(raw)
    strip = lambda life: {k:v for k,v in life.items() if k!="revision"}
    if ordered(strip(old[1])) != ordered(strip(candidate[1])) or [
        ordered(strip(v)) for _,v in sorted(old[2].items())
    ] != [ordered(strip(v)) for _,v in sorted(candidate[2].items())]:
        raise ValueError("Renewal altered fictional state")
    return envelope


class Archive:
    """Bounded individual immutable segments; archive grows on player disk."""
    def __init__(self, path: str|Path):
        self.path = Path(path)

    @contextmanager
    def _connect(self, *, create=False):
        if not create and not self.path.is_file():
            raise ValueError("Archive not found")
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def create(self) -> str:
        # Exclusive create avoids overwriting an archive, even accidentally.
        fd = os.open(self.path, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
        os.close(fd)
        with self._connect(create=True) as db:
            db.executescript("""
              CREATE TABLE meta (id INTEGER PRIMARY KEY CHECK(id=1), chain_id TEXT NOT NULL);
              CREATE TABLE segments(seq INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('snapshot','renewal')),
                  prior TEXT NOT NULL, receipt TEXT UNIQUE NOT NULL, revision INTEGER NOT NULL,
                  raw BLOB NOT NULL CHECK(length(raw)>0 AND length(raw)<=1500000));
              CREATE TABLE world_index(seq INTEGER NOT NULL REFERENCES segments(seq), seed INTEGER NOT NULL,
                  through_year INTEGER NOT NULL, events INTEGER NOT NULL, PRIMARY KEY(seq,seed));
              CREATE INDEX world_year ON world_index(seed,through_year,seq);
              CREATE TRIGGER no_update BEFORE UPDATE ON segments BEGIN SELECT RAISE(ABORT,'immutable segment'); END;
              CREATE TRIGGER no_delete BEFORE DELETE ON segments BEGIN SELECT RAISE(ABORT,'immutable segment'); END;
            """)
            identity = uuid.uuid4().hex
            db.execute("INSERT INTO meta VALUES(1,?)",(identity,))
        return identity

    @staticmethod
    def _receipt(identity, seq, kind, prior, revision, raw):
        return sha(canonical([FORMAT,identity,seq,kind,prior,revision,sha(raw)]))

    @staticmethod
    def _index(parsed):
        return sorted((seed,w["current_year"],len(w["event_log"]))
                      for seed,w in worlds(parsed[1],parsed[2]).items())

    def _verify(self, db, expected_head=None) -> tuple[str,int,str,bytes|None]:
        identity = db.execute("SELECT chain_id FROM meta WHERE id=1").fetchone()[0]
        seq, prior, previous = 0,ZERO,None
        # Stream bounded snapshots without accumulating an unbounded history.
        for n,kind,p,receipt,revision,raw in db.execute(
            "SELECT seq,kind,prior,receipt,revision,raw FROM segments ORDER BY seq"
        ):
            parsed = parse(raw)
            if n != seq+1 or p != prior or revision!=parsed[0]["revision"] or receipt!=self._receipt(identity,n,kind,p,revision,raw):
                raise ValueError("Archive chain mismatch")
            if kind=="renewal":
                if previous is None or renewed(previous)!=raw:
                    raise ValueError("Invalid renewal link")
            elif previous is not None:
                old=parse(previous)
                if revision<=old[0]["revision"]:
                    raise ValueError("Snapshot revisions not increasing")
                compare_history(old,parsed)
            actual=db.execute("SELECT seed,through_year,events FROM world_index WHERE seq=? ORDER BY seed",(n,)).fetchall()
            if actual!=self._index(parsed):
                raise ValueError("Archive index mismatch")
            seq,prior,previous=n,receipt,raw
        if db.execute("SELECT 1 FROM world_index i LEFT JOIN segments s ON i.seq=s.seq WHERE s.seq IS NULL LIMIT 1").fetchone():
            raise ValueError("Orphan archive index")
        if expected_head is not None and expected_head!=prior:
            raise ValueError("Independently pinned archive head differs")
        return identity,seq,prior,previous

    def verify(self, expected_head=None) -> dict:
        with self._connect() as db:
            db.execute("BEGIN")
            identity,seq,head,_=self._verify(db,expected_head)
            return {"format":FORMAT,"chain_id":identity,"segments":seq,"head":head,
                    "origin_authenticated":False,"note":"Checksum chain only; save the head separately."}

    def _append(self, db, identity, seq, head, raw, kind):
        parsed=parse(raw); revision=parsed[0]["revision"];receipt=self._receipt(identity,seq+1,kind,head,revision,raw)
        db.execute("INSERT INTO segments VALUES(?,?,?,?,?,?)",(seq+1,kind,head,receipt,revision,raw))
        db.executemany("INSERT INTO world_index VALUES(?,?,?,?)",[(seq+1,*row) for row in self._index(parsed)])
        return {"sequence":seq+1,"head":receipt,"revision":revision,"kind":kind}

    def append(self, raw: bytes, *, expected_head: str) -> dict:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            identity,seq,head,previous=self._verify(db,expected_head)
            if previous==raw:
                return {"sequence":seq,"head":head,"revision":parse(raw)[0]["revision"],"kind":"already_archived"}
            parsed=parse(raw)
            if previous is not None:
                old=parse(previous)
                if parsed[0]["revision"]<=old[0]["revision"]:
                    raise ValueError("Stale or conflicting archive revision")
                compare_history(old,parsed)
            return self._append(db,identity,seq,head,raw,"snapshot")

    def renew(self, *, expected_head: str) -> tuple[dict,bytes]:
        """Atomically retain old exact bytes and append validated renewal."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            identity,seq,head,previous=self._verify(db,expected_head)
            if previous is None:
                raise ValueError("No archived checkpoint")
            raw=renewed(previous)
            return self._append(db,identity,seq,head,raw,"renewal"),raw

    def extract(self, seq: int, *, expected_head: str) -> bytes:
        if type(seq) is not int or seq<1:
            raise ValueError("Invalid segment")
        with self._connect() as db:
            db.execute("BEGIN");self._verify(db,expected_head)
            row=db.execute("SELECT raw FROM segments WHERE seq=?",(seq,)).fetchone()
            if row is None:raise ValueError("Unknown segment")
            return row[0]

    def search(self, seed: int, year: int, *, expected_head: str,
               after_segment: int=0, limit: int=12) -> list[dict]:
        if any(type(x) is not int for x in (seed,year,after_segment,limit)) or not 0<=seed<=999999 or not 1800<=year<=5000 or after_segment<0 or not 1<=limit<=12:
            raise ValueError("Invalid indexed query")
        with self._connect() as db:
            db.execute("BEGIN");self._verify(db,expected_head)
            return [{"sequence":n,"through_year":y,"event_count":c} for n,y,c in db.execute(
                "SELECT seq,through_year,events FROM world_index WHERE seed=? AND through_year>=? AND seq>? ORDER BY seq LIMIT ?",
                (seed,year,after_segment,limit))]

    def events(self, seq: int, seed: int, *, expected_head: str,
               after: int=-1, limit: int=12, year: int|None=None) -> list[dict]:
        if type(seed) is not int or type(after) is not int or type(limit) is not int or after < -1 or not 1<=limit<=12 or (year is not None and (type(year) is not int or not 1800<=year<=5000)):
            raise ValueError("Invalid historical page")
        parsed=parse(self.extract(seq,expected_head=expected_head))
        w=worlds(parsed[1],parsed[2]).get(seed)
        if w is None:raise ValueError("Unknown archived world")
        # Preserve original causal indexes, never renumber or narrate invented events.
        page=[]
        for i in range(after+1,len(w["event_log"])):
            v=w["event_log"][i]
            if year is None or v["year"]==year:
                page.append({"event_index":i,"event":v})
                if len(page)==limit:break
        return page


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path);sub=p.add_subparsers(dest="op",required=True)
    sub.add_parser("create")
    v=sub.add_parser("verify");v.add_argument("--head")
    for name in ("append","renew","extract","search","events"):
        q=sub.add_parser(name);q.add_argument("--head",required=True)
        if name=="append":q.add_argument("portable",type=Path)
        if name in ("extract","events"):q.add_argument("sequence",type=int)
        if name in ("renew","extract"):q.add_argument("output",type=Path)
        if name in ("search","events"):q.add_argument("seed",type=int);q.add_argument("--after",type=int,default=0 if name=="search" else -1)
        if name=="search":q.add_argument("year",type=int)
        if name=="events":q.add_argument("--year",type=int)
    a=p.parse_args();store=Archive(a.archive)
    if a.op=="create":result={"chain_id":store.create(),"head":ZERO}
    elif a.op=="verify":result=store.verify(a.head)
    elif a.op=="append":
        with a.portable.open("rb") as f:raw=f.read(MAX_ENVELOPE+1)
        result=store.append(raw,expected_head=a.head)
    elif a.op in ("renew","extract"):
        # Never overwrite a saved world; exact bytes also remain in the archive.
        with a.output.open("xb") as f:
            if a.op=="renew":result,raw=store.renew(expected_head=a.head)
            else:raw=store.extract(a.sequence,expected_head=a.head);result={"sha256":sha(raw)}
            f.write(raw)
    elif a.op=="search":result=store.search(a.seed,a.year,expected_head=a.head,after_segment=a.after)
    else:result=store.events(a.sequence,a.seed,expected_head=a.head,after=a.after,year=a.year)
    print(json.dumps(result,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
