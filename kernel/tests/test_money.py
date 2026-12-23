"""Independent exact integer oracle for every new M1 money operation."""
import itertools
import random
import subprocess
from pathlib import Path

CAP = 1_000_000_000_000
LIMITS = [-(2**63), -1, 0, 1, 2, CAP-2, CAP-1, CAP, CAP+1, 2**63-1]
EXE = Path(__file__).resolve().parents[1] / "bin/authority_check"


def oracle(mode, v):
    old, a, b = v
    if not all(0 <= n <= CAP for n in v):
        return None
    if mode == "money_borrow":
        if b != 0:
            return None
        advance = min(a,1_200_000,max(0,3_000_000-old))
        return old+advance,advance
    if mode == "money_post":
        if (a != 0 and b != 0) or b > old or a > CAP-old:
            return None
        return old+a-b, 0
    if b == 0 or b > old or b > CAP-a:
        return None
    return old-b, a+b


def main():
    rng = random.Random(13001)
    cases = list(itertools.product(LIMITS, repeat=3))
    cases.extend((rng.randrange(CAP+1),rng.randrange(CAP+1),rng.randrange(CAP+1))
                 for _ in range(500))
    cases.extend((rng.randrange(CAP+1),0,rng.randrange(CAP+1)) for _ in range(500))
    cases.extend((rng.randrange(CAP+1),rng.randrange(CAP+1),0) for _ in range(500))
    checked = accepted = 0
    thresholds = [0,1,1_199_999,1_200_000,1_200_001,2_999_999,3_000_000,3_000_001,CAP]
    borrow_cases = cases + list(itertools.product(thresholds,thresholds,[0,1]))
    for mode in ("money_post", "money_transfer", "money_borrow"):
        for v in (borrow_cases if mode == "money_borrow" else cases):
            expected=oracle(mode,v)
            p=subprocess.run([str(EXE),mode,*map(str,v)],capture_output=True,text=True,
                             env={},stdin=subprocess.DEVNULL,timeout=3)
            assert not p.stderr, (mode,v,p.stderr)
            if expected is None:
                assert p.returncode==1 and p.stdout=="DENY\n",(mode,v,p)
            else:
                accepted+=1
                assert p.returncode==0 and p.stdout=="M0 "+" ".join(map(str,expected))+"\n",(mode,v,p)
                if mode=="money_transfer":
                    assert sum(expected)==v[0]+v[1]
            checked+=1
    for args in [["money_post","00","0","0"],["money_post","1e2","0","0"],
                 ["money_post","+1","0","0"],["money_post","9223372036854775808","0","0"],
                 ["money_transfer","1","0"],["money_transfer","1","0","0","0"]]:
        p=subprocess.run([str(EXE),*args],capture_output=True,text=True,env={},timeout=3)
        assert p.returncode==1 and p.stdout=="DENY\n" and not p.stderr,args
    print(f"M1 money: {checked} exact comparisons; {accepted} accepted; {checked-accepted} denied; six invalid CLI encodings/arity denied")


if __name__ == "__main__":
    main()
