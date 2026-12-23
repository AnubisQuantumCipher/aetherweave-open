"""Stored-page integrity and exact transport continuation."""
import base64
import json
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"integrations/chatgpt"))
from campaign_archive import parse, ordered, sha
from engine_case import apply, validate_portable
from history_pages import PAGE, LIMIT, encode, pack, rebase, unpack


def advance(cp, base, action, **args):
    return apply(dict(action=action,job_id="a"*64,base_revision=base,args=args,
                      checkpoint=cp,checkpoint_sha256=sha(cp.encode()) if cp else None))["checkpoint"]


@pytest.fixture(scope="module")
def archived():
    first=advance(None,0,"start_life",seed=5)
    outer=json.loads(advance(first,1,"new_life",revision=1,seed=42))
    active=json.loads(outer["active"])
    active.update(revision=1000,story="é"*600000)
    raw=encode(dict(outer,active=encode(active)))
    return raw,pack(raw)


def test_paused_renewal_and_exact_next_turn(archived):
    raw,packed=archived
    assert len(raw.encode())>1100000 and unpack(packed)==raw
    assert validate_portable(packed,1000)["revision"]==1000
    renewed=rebase(packed)
    outer=json.loads(raw)
    expected=encode(dict(outer,active=encode(dict(json.loads(outer["active"]),revision=2))))
    assert unpack(renewed)==expected
    assert parse(ordered(dict(format="aetherweave-save",version=1,revision=2,
                      checkpoint=renewed,checkpoint_sha256=sha(renewed.encode()))))[2].keys()=={1}
    with pytest.raises(ValueError):
        rebase(renewed)
    result=advance(renewed,2,"resume_life",revision=2,slot=1)
    assert validate_portable(result,3)["revision"]==3


@pytest.mark.parametrize("fault",["drop","repeat","swap","offset","digest","root","index","bomb","trailer","limit"])
def test_reject_rewritten_manifest(archived,fault):
    doc=json.loads(archived[1])
    pages=doc["pages"]
    if fault=="drop": pages.pop()
    if fault=="repeat": pages[1]=pages[0]
    if fault=="swap": pages.reverse()
    if fault=="offset": pages[0][0]=False
    if fault=="digest": pages[0][1]="0"*64
    if fault=="root": doc["digest"]="0"*64
    if fault=="index": doc["years"]={"2000":[99]}
    if fault=="bomb": pages[0][2]=base64.b64encode(zlib.compress(b"x"*(PAGE*10))).decode()
    if fault=="trailer": pages[0][2]=base64.b64encode(base64.b64decode(pages[0][2])+b"x").decode()
    if fault=="limit": doc["size"]=LIMIT+1
    with pytest.raises(ValueError):
        validate_portable(encode(doc),1000)
