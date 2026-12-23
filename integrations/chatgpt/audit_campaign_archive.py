"""Disposable real engine campaign; explicit hosted byte limits observed."""
from campaign_archive import Archive, ZERO, ordered, sha, parse, MAX_CHECKPOINT, MAX_ENVELOPE
from engine_case import apply
from tempfile import TemporaryDirectory
from pathlib import Path
import json

def advance(cp,r,action,args):
    x=apply(dict(job_id="0"*64,action=action,args=args,base_revision=r,checkpoint=cp,
                 checkpoint_sha256=sha(cp.encode()) if cp else None))
    return x["checkpoint"],x["card"]
def portable(cp,r):
    return ordered(dict(format="aetherweave-save",version=1,revision=r,checkpoint=cp,checkpoint_sha256=sha(cp.encode())))
def one(seed):
    with TemporaryDirectory() as tmp:
        a=Archive(Path(tmp)/"journal.sqlite");a.create();head=ZERO
        cp,c=advance(None,0,"start_life",{"seed":seed})
        seen=set();last_archived=0;reason="bounded exercise"
        for _ in range(330):
            w=json.loads(json.loads(cp)["active"])["world"];seen.add(w["protagonist_id"])
            if c["revision"]%10==1 or c["stage"]!="playing":
                x=a.append(portable(cp,c["revision"]),expected_head=head);head=x["head"];last_archived=c["revision"]
                print(f"seed {seed}: rev={c['revision']}, year={c['year']}, generations={len(seen)}, raw={len(cp.encode())}, stages={c['stage']}",flush=True)
            if c["stage"]=="ended":
                if not c["heirs"]:reason="no surviving heir";break
                action,args="continue_as_heir",{"heir_id":c["heirs"][0]["id"]}
            elif c["stage"]=="legacy":
                action,args="choose_legacy",{"choice_id":c["legacy"]["choices"][0]["id"]}
            elif c["stage"]=="favor":
                action,args="answer_family_offer",{"choice_id":"accept"}
            else:
                action,args="play_one_year",{"choice_id":"family" if any(q["id"]=="family" for q in c["choices"]) else "drift"}
            nextcp,nextc=advance(cp,c["revision"],action,{"revision":c["revision"],**args})
            raw=portable(nextcp,nextc["revision"])
            if len(nextcp.encode())>MAX_CHECKPOINT or len(raw)>MAX_ENVELOPE:
                reason=f"next candidate exceeds hosted budget raw={len(nextcp.encode())} envelope={len(raw)}";break
            cp,c=nextcp,nextc
        if c["revision"]!=last_archived:
            x=a.append(portable(cp,c["revision"]),expected_head=head);head=x["head"]
        result=a.verify(head)
        assert a.extract(result["segments"],expected_head=head)==portable(cp,c["revision"])
        print(f"RESULT seed={seed} generations={len(seen)} revision={c['revision']} year={c['year']} segments={result['segments']} raw={len(cp.encode())} stop={reason}",flush=True)
for seed in [5,100,42]:one(seed)
