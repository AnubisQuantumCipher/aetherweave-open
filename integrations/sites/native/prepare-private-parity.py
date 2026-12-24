"""Prepare a disposable owner-only worker for local parity checks. No access changes."""
from pathlib import Path
from hashlib import sha256
import argparse

PIN = "7118f3e570bc2f566a67901244bd253ca0f9821eff9813a1691a624788471592"
PREFIXES = ("const agencyStepKinds=", ' return keys(p,["actions","budget_cents"])')


def prepare(baseline, target):
    source = baseline.read_bytes()
    if sha256(source).hexdigest() != PIN:
        raise ValueError("Expected the exact v0.24 private overlay")
    old = source.splitlines(keepends=True)
    shared = (Path(__file__).parent / "source/index.js").read_bytes().splitlines(keepends=True)
    revised = old.copy()
    for key in PREFIXES:
        (index,) = [i for i,line in enumerate(old) if line.startswith(key.encode())]
        (revised[index],) = [line for line in shared if line.startswith(key.encode())]
    if len([1 for a,b in zip(old,revised) if a!=b]) != 2:
        raise ValueError("Expected exactly two action schema changes")
    with target.open("xb") as f:
        f.write(b"".join(revised))
    print("Two schema lines changed. Other bytes match the pinned overlay.",sha256(target.read_bytes()).hexdigest())


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("baseline",type=Path)
    p.add_argument("target",type=Path)
    args=p.parse_args()
    prepare(args.baseline,args.target)

