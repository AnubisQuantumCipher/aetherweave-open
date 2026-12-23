"""Synthetic differential tests; no save writes and no simulator monkeypatching."""
import itertools
import random
import subprocess
import sys
import unittest
from pathlib import Path

MAX_CENTS = 1_000_000_000_000
EXE = Path(__file__).resolve().parents[1] / "bin/authority_check"

def check(op, *values):
    if any(type(v) is not int or not -2**63 <= v < 2**63 for v in values):
        return False
    completed = subprocess.run([str(EXE),op,*map(str,values)],capture_output=True,text=True,timeout=3,check=False)
    if completed.returncode == 0 and completed.stdout == "ALLOW\n" and not completed.stderr:
        return True
    if completed.returncode == 1 and completed.stdout == "DENY\n" and not completed.stderr:
        return False
    raise AssertionError(("unexpected native protocol",completed.returncode,completed.stdout,completed.stderr))

def turn_oracle(kind,oy,ny,orev,nrev):
    return 1800 <= oy <= 5000 and 1800 <= ny <= 5000 and 1 <= orev < 1000 and nrev == orev + 1 and ny == oy + (kind == "annual")

def transfer_oracle(d,r,a,nd,nr):
    return 0 <= d <= MAX_CENTS and 0 <= r <= MAX_CENTS and 0 < a <= d and 0 <= nd <= MAX_CENTS and 0 <= nr <= MAX_CENTS and nd == d-a and nr == r+a and nd+nr == d+r

class Cases(unittest.TestCase):
    def test_turn_boundaries(self):
        cases=0
        for kind,oy,ny,orev,nrev in itertools.product(("annual","nonannual"),(1799,1800,2017,4999,5000,5001),(1799,1800,1801,2017,2018,4999,5000,5001),(0,1,79,999,1000),(1,2,79,80,999,1000,1001)):
            self.assertEqual(check(kind,oy,ny,orev,nrev),turn_oracle(kind,oy,ny,orev,nrev),(kind,oy,ny,orev,nrev))
            cases += 1
        print(f"turn differential cases: {cases}")
    def test_transfer_boundaries(self):
        rng=random.Random(0xAE7A)
        cases=0
        for d,r,a in itertools.product((-1,0,1,5000,MAX_CENTS-1,MAX_CENTS,MAX_CENTS+1),repeat=3):
            for nd,nr in ((d-a,r+a),(d-a+1,r+a-1),(d,r)):
                self.assertEqual(check("transfer",d,r,a,nd,nr),transfer_oracle(d,r,a,nd,nr),(d,r,a,nd,nr))
                cases += 1
        for _ in range(100):
            d,r,a=(rng.randrange(MAX_CENTS+1) for _ in range(3)); nd,nr=d-a,r+a
            self.assertEqual(check("transfer",d,r,a,nd,nr),transfer_oracle(d,r,a,nd,nr))
            cases += 1
        print(f"transfer differential cases: {cases}")
    def test_hostile_protocol(self):
        for v in (True,1.5,2**63,-2**63-1,None,"80"):
            self.assertFalse(check("nonannual",2017,2017,79,v))
        for args in ([],["unknown",1,2,3,4],["annual",1,2,3],["annual","NaN",2017,79,80],["transfer",1,2,3,4,"1e100"]):
            p=subprocess.run([str(EXE),*map(str,args)],capture_output=True,text=True,timeout=3)
            self.assertEqual((p.returncode,p.stdout),(1,"DENY\n"),args)
        for v in (-2**63,2**63-1):
            self.assertFalse(check("annual",v,2018,79,80))
            self.assertFalse(check("transfer",v,0,1,0,1))
if __name__ == "__main__": unittest.main()
