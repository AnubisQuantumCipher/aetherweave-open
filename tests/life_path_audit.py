"""Matched-seed gameplay experiment. No live saves, network, or author mode."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()/"src"))
from aetherweave.models import WorldState
from aetherweave.simulation import create_initial_world, default_director
from aetherweave.simulation.year_plan import describe, run

SEEDS=(0,1,2,3,4,5,6,7,8,9,42,100)
HORIZON=5
PATHS=("health_focus","career_push","financial_focus","family_time")
def play(start, path):
    w=WorldState.model_validate_json(start.model_dump_json())
    selected=0
    for _ in range(HORIZON):
        if w.protagonist().death_year is not None:break
        offered={x["id"] for x in describe(w)["choices"]}
        chosen=path if path in offered else "restore_balance"
        selected+=chosen==path
        run(w,chosen)
        w=WorldState.model_validate_json(w.model_dump_json())
    return w,selected
def metrics(w):
    c=w.protagonist()
    return {"year":w.current_year,"age":w.current_year-c.birth_year,"stress":round(c.health.stress_load,6),
            "vitality":round(c.health.vitality,6),"career":round(c.career.human_capital,6),
            "net_liquid":round(c.finances.liquid_savings-c.finances.debt_principal,2),
            "income":round(c.finances.annual_income,2),"death_year":c.death_year}
def audit():
    rows=[]; counts={"eligible_health_career_pairs":0,"health_lower_stress":0,"health_greater_vitality":0,
                    "career_higher_capital":0,"eligible_budget_family_pairs":0,"budget_higher_net_liquid":0,
                    "family_bond_pairs":0,"family_bond_higher_trust":0}
    for seed in SEEDS:
        start=create_initial_world(seed)
        for _ in range(25-5):
            if default_director(start).run_year().death_occurred:break
        if start.protagonist().death_year is not None:
            rows.append({"seed":seed,"skipped":"died before comparison"});continue
        result={}
        for path in PATHS:
            w,n=play(start,path);result[path]={**metrics(w),"chosen_years":n}
        h,c,b,f=(result[x] for x in PATHS)
        if h["chosen_years"]==c["chosen_years"]==HORIZON:
            counts["eligible_health_career_pairs"]+=1
            counts["health_lower_stress"]+=h["stress"]<c["stress"]
            counts["health_greater_vitality"]+=h["vitality"]>c["vitality"]
            counts["career_higher_capital"]+=c["career"]>h["career"]
        if b["chosen_years"]==f["chosen_years"]==HORIZON:
            counts["eligible_budget_family_pairs"]+=1
            counts["budget_higher_net_liquid"]+=b["net_liquid"]>f["net_liquid"]
        contacts=[x for x in describe(start)["choices"] if x["id"].startswith("bond:") and start.graph.get(x["target_id"],start.protagonist_id) is not None]
        if contacts:
            pick=contacts[0];target=pick["target_id"]
            bond,n=play(start,pick["id"]);rest,m=play(start,"restore_balance")
            rb=bond.graph.get(target,bond.protagonist_id);rr=rest.graph.get(target,rest.protagonist_id)
            if n==m==HORIZON and rb is not None and rr is not None:
                counts["family_bond_pairs"]+=1
                counts["family_bond_higher_trust"]+=rb.trust>rr.trust
                result["bond"]={"target":target,"trust":rb.trust,"rest_trust":rr.trust}
        rows.append({"seed":seed,"initial":metrics(start),"paths":result})
    print(json.dumps({"seeds":list(SEEDS),"horizon":HORIZON,"metrics":counts,"rows":rows},indent=2))
    # Gate broad causal differentiation, while not asserting every life gets
    # the same result or a choice guarantees survival / promotion / wealth.
    assert counts["eligible_health_career_pairs"]>=6
    assert counts["health_lower_stress"]>=counts["eligible_health_career_pairs"]*0.65
    assert counts["career_higher_capital"]>=counts["eligible_health_career_pairs"]*0.60
    assert counts["eligible_budget_family_pairs"]>=6
    assert counts["budget_higher_net_liquid"]>=counts["eligible_budget_family_pairs"]*0.50
    assert counts["family_bond_pairs"]>=5
    assert counts["family_bond_higher_trust"]>=counts["family_bond_pairs"]*0.60
if __name__=="__main__": audit()
