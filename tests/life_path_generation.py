"""Two complete fictional lives through the native checkpoint adapter.

Run from the source checkout with the Sites dependencies. No network, owner
data, or hosted service is used. The observed cap comes from the Worker.
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT/"src"), str(ROOT/"integrations/chatgpt"),
                str(ROOT/"integrations/sites/native/source")]
import engine_case

def main():
    checkpoint = None
    revision = 0
    peak = 0
    def call(action, args):
        nonlocal checkpoint, revision, peak
        if action != "start_life":
            args = {**args, "revision": revision}
        result = engine_case.apply({"job_id": f"synthetic-path-{revision}", "action": action,
            "args": args, "base_revision": revision, "checkpoint": checkpoint,
            "checkpoint_sha256": hashlib.sha256(checkpoint.encode()).hexdigest() if checkpoint else None})
        checkpoint = result["checkpoint"]
        revision = result["card"]["revision"]
        peak = max(peak, len(checkpoint.encode()))
        assert peak <= 1_100_000, (revision, peak)
        return result["card"]
    card = call("start_life", {"seed":5})
    for _ in range(105):
        if card["stage"] != "playing":
            break
        card = call("play_one_year", {"choice_id":"family"})
    assert card["stage"] == "ended" and card["heirs"]
    print("Parent life complete:", revision, "peak bytes", peak, "heirs", len(card["heirs"]))
    card = call("continue_as_heir", {"heir_id":card["heirs"][0]["id"]})
    card = call("choose_legacy", {"choice_id":"share"})
    for _ in range(105):
        if card["stage"] == "ended":
            break
        if card["stage"] == "favor":
            card = call("answer_family_offer", {"choice_id":"accept"})
        elif card["stage"] == "playing":
            card = call("play_planned_year", {"plan_id":"restore_balance"})
        else:
            raise AssertionError(card["stage"])
    assert card["stage"] == "ended"
    print("Second life complete:", revision, "peak bytes", peak, "heirs", len(card["heirs"]))
    plan = engine_case.inspect(checkpoint,None,"","plan")
    assert plan["life_path"]["recent"] and plan["life_path"]["ancestral_recent"]
    print("Current and ancestral records", len(plan["life_path"]["recent"]), len(plan["life_path"]["ancestral_recent"]))

if __name__ == "__main__":
    main()
