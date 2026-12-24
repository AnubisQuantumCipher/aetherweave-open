"""Build disposable v0.27 owner-only wrapper from exact v0.26 private source.

Only the action enum changes. The private source itself is not distributed.
"""
from pathlib import Path
from hashlib import sha256
import sys

PIN="4b26ed1f8218ceba7ddcb57bdc8993a28b0bb6c99900c5e2b1f0f1ca6b868468"

def prepare(baseline: Path, target: Path):
    old=baseline.read_bytes()
    if sha256(old).hexdigest()!=PIN:
        raise ValueError("Expected exact v0.26 private wrapper.")
    prefix=b"const agencyStepKinds="
    lines=old.splitlines(keepends=True)
    src=(Path(__file__).parent/"source/index.js").read_bytes().splitlines(keepends=True)
    (i,)=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    (new,)=[line for line in src if line.startswith(prefix)]
    updated=lines.copy();updated[i]=new
    if sum(a!=b for a,b in zip(lines,updated))!=1:
        raise ValueError("Expected one schema line change.")
    with target.open("xb") as f:f.write(b"".join(updated))

if __name__=="__main__":
    prepare(Path(sys.argv[1]),Path(sys.argv[2]))
