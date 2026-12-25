import json


def verify(card, actor, entries, opening, closing):
    summary = card["year_summary"]
    f = summary["finances"]
    m = f["movements_v1"]
    assert len(json.dumps(m,separators=(",", ":"),ensure_ascii=False).encode()) <= 8192
    assert m["actor_id"] == actor.id == summary["protagonist_id"]
    assert m["year"] == summary["from_year"] and m["revision"] == card["revision"]
    assert (m["income_open_cents"],m["income_close_cents"]) == (opening["annual_income"],closing["annual_income"])
    assert len(m["entries"]) == len(entries) <= 32
    additional = {"liquid_savings":0, "debt_principal":0}
    for i,(e,raw) in enumerate(zip(m["entries"],entries,strict=True)):
        op,key,*v = raw
        assert (e["index"], e["account"]) == (i,key)
        if op == "post":
            expected = v
        else:
            _,_,_,a,b,amount,x,y = v
            expected = [a,0,amount,x] if op == "donor" else [b,amount,0,y]
        assert [e[x+"_cents"] for x in ("before","credit","debit","after")] == expected
        if key in additional and e["source"] != "budget":
            additional[key] += expected[-1] - expected[0]
    for name,k in [("cash","liquid_savings"),("debt","debt_principal")]:
        delta = f[name+"_close_cents"] - f[name+"_open_cents"]
        assert additional[k] == (f["other_"+name+"_change_cents"] if f["budget"] else delta)
    if f["budget"]:
        assert m["budget_event_index"] == f["budget"]["event_index"]
    return m
