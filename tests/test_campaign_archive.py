from pathlib import Path
import sys, sqlite3
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"integrations/chatgpt"))
from campaign_archive import Archive, ZERO, ordered, sha, parse, renewed, worlds, MAX_ENVELOPE
from engine_case import apply


def turn(cp,revision,action,args):
    result=apply(dict(job_id="a"*64,action=action,args=args,base_revision=revision,
                      checkpoint=cp,checkpoint_sha256=sha(cp.encode()) if cp is not None else None))
    return result["checkpoint"],result["card"]


def envelope(cp,revision):
    return ordered(dict(format="aetherweave-save",version=1,revision=revision,checkpoint=cp,checkpoint_sha256=sha(cp.encode())))


def boundary(raw):
    e,active,paused=parse(raw);active["revision"]=1000
    cp=ordered(dict(active=ordered(active).decode(),paused=ordered({"lives":{str(k):v for k,v in paused.items()}}).decode() if paused else None)).decode()
    return envelope(cp,1000)


def fixture_checkpoint():
    cp,card=turn(None,0,"start_life",{"seed":43})
    cp,card=turn(cp,card["revision"],"new_life",{"revision":card["revision"],"seed":5})
    cp,card=turn(cp,card["revision"],"play_one_year",{"revision":card["revision"],"choice_id":"family"})
    return cp,card


def test_archive_renewal_real_engine_and_exact_paused_world(tmp_path):
    cp,card=fixture_checkpoint();old=envelope(cp,card["revision"])
    archive=Archive(tmp_path/"archive.db");archive.create()
    with pytest.raises(FileExistsError):archive.create()
    one=archive.append(old,expected_head=ZERO)
    assert archive.append(old,expected_head=one["head"])["kind"]=="already_archived"
    # Synthetic transport revision cap fixture; no fictional age/year/event fabricated.
    capped=boundary(old);two=archive.append(capped,expected_head=one["head"])
    with pytest.raises(ValueError):archive.append(old,expected_head=two["head"])
    three,raw=archive.renew(expected_head=two["head"])
    assert archive.extract(2,expected_head=three["head"])==capped
    assert archive.extract(3,expected_head=three["head"])==raw
    assert archive.verify(three["head"])["segments"]==3
    assert archive.verify(three["head"])["origin_authenticated"] is False
    e,a,p=parse(raw);assert e["revision"]==2 and list(p)==[1]
    assert worlds(a,p)==worlds(*parse(capped)[1:])
    # Renewed original active plus archived life; actual engine continues one year.
    nxt,card2=turn(e["checkpoint"],2,"play_one_year",{"revision":2,"choice_id":"family"})
    assert card2["revision"]==3 and card2["year"]==card["year"]+1
    four=archive.append(envelope(nxt,3),expected_head=three["head"])
    assert archive.verify(four["head"])["segments"]==4
    assert archive.search(5,2000,expected_head=four["head"])[0]["sequence"]==1
    assert archive.events(4,5,expected_head=four["head"])[0]["event_index"]==0
    with pytest.raises(ValueError):archive.verify(three["head"])


def test_tamper_and_bounds_fail_closed(tmp_path):
    cp,c=fixture_checkpoint();raw=envelope(cp,c["revision"]);a=Archive(tmp_path/"archive.db");a.create()
    x=a.append(raw,expected_head=ZERO)
    with pytest.raises(ValueError):a.append(b"x"*(MAX_ENVELOPE+1),expected_head=x["head"])
    with pytest.raises(ValueError):a.renew(expected_head=x["head"])
    with sqlite3.connect(a.path) as db:
        with pytest.raises(sqlite3.DatabaseError):db.execute("DELETE FROM segments")
        db.execute("UPDATE world_index SET events=events+1")
    with pytest.raises(ValueError,match="index"):a.verify(x["head"])
    assert a.path.exists()


def test_renewal_replay_equivalence(tmp_path):
    cp,c=fixture_checkpoint();raw=boundary(envelope(cp,c["revision"]));rebased=renewed(raw)
    # Rebase order preserved, annual next state same as a lower-revision original.
    e,a,p=parse(rebased)
    b,_,_=parse(envelope(cp,c["revision"]))
    nxt1,c1=turn(b["checkpoint"],c["revision"],"play_one_year",{"revision":c["revision"],"choice_id":"family"})
    nxt2,c2=turn(e["checkpoint"],e["revision"],"play_one_year",{"revision":e["revision"],"choice_id":"family"})
    assert worlds(*parse(envelope(nxt1,c1["revision"]))[1:])==worlds(*parse(envelope(nxt2,c2["revision"]))[1:])


def test_competing_append_preserves_exact_bytes_and_pinned_history(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    cp,c=fixture_checkpoint();raw=envelope(cp,c["revision"])+b"\n"
    a=Archive(tmp_path/"archive.db");a.create();one=a.append(raw,expected_head=ZERO)
    assert a.extract(1,expected_head=one["head"])==raw
    next_cp,next_c=turn(cp,c["revision"],"play_one_year",{"revision":c["revision"],"choice_id":"family"})
    raw2=envelope(next_cp,next_c["revision"])
    def attempt():
        try:return a.append(raw2,expected_head=one["head"])
        except ValueError:return None
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:attempt(),range(2)))
    winners=[r for r in results if r is not None];assert len(winners)==1
    head=winners[0]["head"];assert a.verify(head)["segments"]==2
    for item in a.events(2,5,year=next_c["year"],expected_head=head):
        assert item["event"]["year"]==next_c["year"]
