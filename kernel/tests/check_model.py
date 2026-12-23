"""Check six independent abstract properties, with a non-vacuity check each."""
import subprocess
from pathlib import Path
from shutil import which

solver_dir = Path(which("gnatprove")).resolve().parents[1] / "libexec/spark/bin"
for tool, options in [("z3", []), ("cvc5", ["--incremental"])]:
    path = solver_dir / tool
    model = Path(__file__).resolve().with_name("independent.smt2")
    r = subprocess.run([str(path), *options, str(model)], check=True, text=True,
                       capture_output=True, timeout=30)
    print(tool, r.stdout.split())
    if r.stderr or r.stdout.split() != ["sat", "unsat"] * 6:
        raise SystemExit(f"Model inconclusive or contradicted: {r.stderr}")
print("PASS abstract success and refusal predicates for clocks, ambient, and cents in both solvers")
