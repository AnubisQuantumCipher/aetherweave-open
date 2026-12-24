"""Copy only exact shared goal contract lines into pinned private v0.25 wrapper."""
from pathlib import Path
from hashlib import sha256
import argparse
PIN = "4235c869f8008b59b932810109f7674681ae53750743d0064d457ae8d0817149"
PREFIXES = ("const agencyStepKinds=", "const goalFields=", "const goalArgs=", ' {name:"preview_shared_ambition",',
            ' {name:"shared_ambition_propose",', ' if(action==="shared_ambition_propose")',
            '  if(name==="preview_shared_ambition")', '  return j&&["shared_ambition_status",')
def prepare(baseline, target):
    raw=baseline.read_bytes()
    if sha256(raw).hexdigest()!=PIN: raise ValueError("Expected exact qualified private v0.25 runtime wrapper")
    old=raw.splitlines(keepends=True)
    shared=(Path(__file__).parent/"source/index.js").read_bytes().splitlines(keepends=True)
    revised=old.copy()
    for prefix in PREFIXES:
        (i,)=[i for i,line in enumerate(old) if line.startswith(prefix.encode())]
        (revised[i],)=[line for line in shared if line.startswith(prefix.encode())]
    (n,)=[i for i,line in enumerate(revised) if line.startswith(b"const goalKeys=")]
    (added,)=[line for line in shared if line.startswith(b"const goalRequired=")]
    revised.insert(n+1,added)
    assert sum(a!=b for a,b in zip(old,revised[:n+1]+revised[n+2:]))==len(PREFIXES)
    with target.open("xb") as f:f.write(b"".join(revised))
    print("Exact private schema/projection changes only",sha256(target.read_bytes()).hexdigest())
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("baseline",type=Path);ap.add_argument("target",type=Path)
    a=ap.parse_args();prepare(a.baseline,a.target)
