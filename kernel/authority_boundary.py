"""Optional candidate process boundary. No imports or writes to a living save."""
from pathlib import Path
import re
import subprocess

EXE = Path(__file__).resolve().parent / "bin/authority_check"
MAX_CENTS = 1_000_000_000_000
DECIMAL = re.compile(r"([0-9]{1,11})(?:[.]([0-9]{1,2}))?\Z",re.ASCII)

def decimal_text_to_cents(value: str) -> int:
    """Do not accept floats, implicitly round, normalize exponents, or accept signs."""
    if type(value) is not str or (m:=DECIMAL.fullmatch(value)) is None:
        raise ValueError("unsupported money representation")
    cents=int(m[1])*100+int((m[2] or "").ljust(2,"0"))
    if cents>MAX_CENTS:
        raise ValueError("money outside candidate cents profile")
    return cents

def check(operation: str, *values: int, executable: Path=EXE) -> bool:
    """Reject unexpected process output, timeout, bad types and out-of-range input."""
    limits={"annual":4,"nonannual":4,"transfer":5}
    if type(operation) is not str or limits.get(operation)!=len(values):
        return False
    if any(type(v) is not int or not -(2**63)<=v<2**63 for v in values):
        return False
    try:
        p=subprocess.run([str(executable),operation,*map(str,values)],capture_output=True,text=True,timeout=3,check=False)
    except (OSError,subprocess.TimeoutExpired):
        return False
    return p.returncode==0 and p.stdout=="ALLOW\n" and p.stderr==""
