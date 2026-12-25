"""Disposable twelve-life native financial ledger. Requires Python assertions."""
import gzip
import json
from decimal import Decimal
from hashlib import sha256
from traceback import format_exc

import engine_case as api
from history_pages import unpack

COUNT = "inventory_count_v1"
ROOM = "rent_room_v1"
YEARS = ("play_one_year", "play_planned_year")
FIELDS = ("liquid_savings", "debt_principal", "real_estate_value", "depreciating_assets")


def emit(**row):
    print(json.dumps(row, separators=(",", ":")), flush=True)


def digest(raw):
    return sha256(raw.encode()).hexdigest()


def balances(w, actor):
    f = w["characters"][actor]["finances"]
    data = f.get("money_cents")
    if data is None:
        return tuple(round(Decimal(str(f[k])) * 100) for k in FIELDS)
    assert all(type(data[k]) is int and data[k] >= 0 for k in FIELDS)
    return tuple(data[k] for k in FIELDS)


def annual(old, new, card, paid):
    actor = old["protagonist_id"]
    f = card["year_summary"]["finances"]
    x, y = balances(old, actor)[:2], balances(new, actor)[:2]
    assert x == (f["cash_open_cents"], f["debt_open_cents"])
    assert y == (f["cash_close_cents"], f["debt_close_cents"])
    b = f["budget"]
    if COUNT in paid:
        assert f[COUNT]["step_index"] == paid[COUNT]
    if "course" in paid:
        assert f["prior_vocational_fees"]["paid_cents"] == 2500
        assert f["prior_vocational_fees"]["step_indices"] == [paid["course"]]
    if not b:
        return dict(budget=None, other=[y[0]-x[0], y[1]-x[1]], prepaid=paid.copy())
    event = new["event_log"][b["event_index"]]
    assert event["actor_id"] == actor and event["year"] == old["current_year"]
    assert all(type(v) is int for v in b.values())
    assert all(b[k] == v for k, v in event["impacts"].items())
    p = f["payroll"]
    wage = p["settlement_wage_cents"]
    assert p["budget_event_index"] == b["event_index"]
    assert p["separate_tuition_debit_cents"] == 0
    assert round(Decimal(wage)*p["study_pay_percent"]*p["sick_pay_percent"]/10000) == b["gross_cents"]
    assert round(Decimal(b["gross_cents"])/5) == b["tax_cents"]
    assert b["gross_cents"] - b["tax_cents"] == p["after_tax_cents"]
    assert p["after_tax_cents"] + b["draw_cents"] + b["borrowing_cents"] + b["unmet_cents"] == (
        b["essential_cents"] + b["discretionary_cents"] + b["debt_service_cents"] + b["savings_cents"])
    cash = b["savings_cents"] - b["draw_cents"]
    debt = b["borrowing_cents"] - b["debt_service_cents"]
    assert cash == b["cash_after_cents"] - b["cash_before_cents"]
    assert debt == b["debt_after_cents"] - b["debt_before_cents"]
    other = [y[0]-x[0]-cash, y[1]-x[1]-debt]
    assert other == [f["other_cash_change_cents"], f["other_debt_change_cents"]]
    assert b.get("prepaid_rent_cents", 0) == (120000 if ROOM in paid else 0)
    if ROOM in paid:
        assert b["essential_cents"] + 120000 == b["full_essential_cents"]
        assert b["rent_step_index"] == paid[ROOM]
    if COUNT in paid:
        assert f[COUNT]["combined_net_earnings_cents"] == p["after_tax_cents"] + 2560
    return dict(budget=b, wage=wage, study=p["study_pay_percent"], sick=p["sick_pay_percent"], other=other)


def transfer(action, args, before, after):
    old, new = before["world"], after["world"]
    heir = new["protagonist_id"]
    if action == "continue_as_heir":
        donor, recipient = old["protagonist_id"], heir
        assert args["heir_id"] == heir and donor != heir
        assert old["characters"][donor]["death_year"] is not None
        cash, debt, home, assets = balances(old, donor)
        amount = round(Decimal(max(0, cash + home + assets - debt))/2)
        scene = after["legacy"]
        assert (scene["parent_id"], scene["heir_id"], scene["inherited_cents"]) == (donor, heir, amount)
    elif action == "choose_legacy":
        scene = before["legacy"]
        donor, recipient = heir, scene["sibling_id"]
        amount = scene["share_cents"] if args["choice_id"] == "share" else 0
        if amount:
            assert amount == min(100000, scene["inherited_cents"] // 10, balances(old, donor)[0])
    else:
        donor, recipient = before["favor"]["sibling_id"], heir
        amount = before["favor"]["cents"]
    if action != "continue_as_heir":
        e = new["event_log"][-1]
        assert e["involved"][0] == heir
        if amount:
            assert e["involved"][1] == (recipient if donor == heir else donor)
    money = list(balances(old, donor))
    left = amount
    for i in (0, 2, 3):
        debit = min(money[i], left)
        money[i] -= debit
        left -= debit
    assert left == 0 and tuple(money) == balances(new, donor)
    if recipient:
        prior = list(balances(old, recipient))
        prior[0] += amount
        assert tuple(prior) == balances(new, recipient)
    return dict(donor=donor, recipient=recipient, amount=amount)


def ordinary(cp, card, founder, seed, attempted):
    age = card["age"]
    if founder and age in (18, 19, 20):
        steps = [("apply_job", "salesperson", 60, 0), ("work", "", 480, 0),
                 (COUNT, "inventory", 120, 0), ("course", "kitchen", 60, 2500)]
        if age > 18:
            a = api.inspect(cp, operation="life_action_catalog")["kinds"][0]["availability"]
            steps = [(ROOM, a["contracts"]["room_v1"]["location_id"], 30, 120000)]
        for kind, subject, minutes, cap in steps:
            if (age, kind) in attempted:
                continue
            attempted.add((age, kind))
            step = dict(kind=kind, subject=subject, minutes=minutes, amount_cents=0)
            params = dict(kind="everyday", parameters=dict(actions=[step], budget_cents=cap))
            q = api.inspect(cp, operation="preview_life_action", args=params)
            if "error" in q:
                emit(seed=seed, age=age, skipped=kind, reason=q["error"])
                continue
            assert q["quoted_cents"] == cap and q["revision"] == card["revision"]
            return "life_action_decide", dict(**params, offer_digest=q["offer_digest"]), q
    if founder and 14 <= age <= 18:
        plan = "learn:negotiation" if age == 14 else "practice:negotiation"
        if age == 18:
            plan = "education_study"
        if plan in {c["id"] for c in api.inspect(cp, operation="plan")["choices"]}:
            return "play_planned_year", dict(plan_id=plan), None
    choice = "family" if seed % 2 else "social"
    if (founder and age <= 13) or choice not in {c["id"] for c in card["choices"]}:
        choice = "drift"
    return "play_one_year", dict(choice_id=choice), None


def choose(seed, cp, card, founder, attempted):
    if not cp:
        return "start_life", dict(seed=seed), None
    if card["stage"] == "ended":
        return "continue_as_heir", dict(heir_id=card["heirs"][0]["id"]), None
    if card["stage"] == "legacy":
        options = {c["id"] for c in card["legacy"]["choices"]}
        return "choose_legacy", dict(choice_id="share" if "share" in options else "keep"), None
    if card["stage"] == "favor":
        return "answer_family_offer", dict(choice_id="accept"), None
    assert card["stage"] == "playing"
    return ordinary(cp, card, founder, seed, attempted)


def settled(old, new, card, q, paid):
    receipt = card["life_action_receipt"]
    idx = receipt["event_index"] - 1
    event = new["event_log"][idx]
    kind = q["parameters"]["actions"][0]["kind"]
    actor = old["protagonist_id"]
    assert actor == event["actor_id"] == q["actor_id"]
    assert q["offer_digest"] in receipt["tags"] and event["impacts"] == q["outcomes"][0]["impacts"]
    assert q["quoted_cents"] == receipt["impacts"]["spent_cents"]
    a, b = balances(old, actor), balances(new, actor)
    assert a[1:] == b[1:] and b[0]-a[0] == (2560 if kind == COUNT else -q["quoted_cents"])
    if kind == COUNT:
        t = receipt[COUNT]
        assert t == dict(q[COUNT], settled=True)
        assert (t["task_gross_cents"], t["withheld_cents"], t["task_net_cents"]) == (3200, 640, 2560)
    if kind == ROOM:
        assert receipt["room_v1"] == q["room_v1"] and receipt["room_v1"]["occupied"]
    assert kind not in paid
    paid[kind] = idx
    return dict(kind=kind, index=idx, impacts=event["impacts"])


def verify(job, result, before, paid, years):
    cp, card = result["checkpoint"], result["card"]
    action, rev = job["action"], job["base_revision"]+1
    assert card["revision"] == rev
    raw = cp.encode()
    if len(raw) > 1100000:
        raise OverflowError("checkpoint")
    restored = json.loads(json.dumps(dict(checkpoint=cp, revision=rev)))["checkpoint"]
    assert restored.encode() == raw
    expected = {k:v for k,v in card.items() if k not in ("plan_receipt","year_summary","life_action_receipt")}
    assert api.validate_portable(restored, rev) == expected, list(expected)
    after = json.loads(json.loads(unpack(cp))["active"])
    w = after["world"]
    events = w["event_log"]
    if len(events) > 20000:
        raise OverflowError("events")
    actor = w["protagonist_id"]
    replay = action not in YEARS or card["stage"] == "ended" or years == 5
    if replay:
        assert api.apply(job) == result
    if before:
        old = before["world"]
        assert old["event_log"] == events[:len(old["event_log"])]
        assert w["current_year"] == old["current_year"] + int(action in YEARS)
        assert (old["protagonist_id"] != actor) == (action == "continue_as_heir")
    row = dict(rev=rev, year=card["year"], age=card["age"], actor=actor, stage=card["stage"],
               action=action, cents=balances(w, actor), events=len(events), size=len(raw),
               replay=replay, sha=digest(cp))
    return after, row


def run(seed):
    cp = card = before = None
    founder, years, attempted, paid = True, 0, set(), {}
    for rev in range(1,181):
        action, args, q = choose(seed, cp, card, founder, attempted)
        if cp:
            args["revision"] = rev-1
        job = dict(job_id=f"lifetime-{seed}-{rev}", action=action, args=args, base_revision=rev-1,
                   checkpoint=cp, checkpoint_sha256=digest(cp) if cp else None)
        result = api.apply(job)
        if not founder and action in YEARS:
            years += 1
        after, row = verify(job, result, before, paid, years)
        cp, card = result["checkpoint"], result["card"]
        if action in YEARS:
            row.update(annual(before["world"],after["world"],card,paid))
            paid.clear()
        elif q:
            row.update(settled(before["world"],after["world"],card,q,paid))
        elif before:
            row.update(transfer(action,args,before,after))
            founder = False
        row["choice"] = args.get("choice_id",args.get("plan_id"))
        emit(seed=seed, **row)
        before = after
        if card["stage"] == "ended" and founder:
            with gzip.open(f"death-{seed}.gz", "xb") as death:
                death.write(cp.encode())
        if card["stage"] == "ended" and (not founder or not card["heirs"]):
            return "no_heir" if founder else "second_death"
        if years == 5 and card["stage"] == "playing":
            return "five_heir_years"
    return "revision_cap"


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    for seed in range(571001,571013):
        try:
            emit(seed=seed, stop=run(seed))
        except Exception as exc:
            emit(seed=seed, stop=type(exc).__name__, detail=format_exc()[-900:])
