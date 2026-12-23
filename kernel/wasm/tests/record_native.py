"""Record original M0 oracle tests while comparing their native process outputs."""
import importlib.util,unittest,subprocess,runpy,json,sys,os
from pathlib import Path
native=Path(sys.argv[1]).resolve()
outfile=Path(sys.argv[2])
orig=subprocess.run
counts={}
with outfile.open("w") as f:
 def record(args,*a,**kw):
    if Path(args[0]).resolve()!=native/"bin/authority_check":raise AssertionError("unexpected command")
    result=orig(args,*a,**kw)
    assert result.stderr=="",(args,result.stderr)
    row={"args":list(map(str,args[1:])),"returncode":result.returncode,"stdout":result.stdout,"stderr":result.stderr}
    f.write(json.dumps(row,separators=(",",":"))+"\n")
    counts[row["args"][0] if row["args"] else "<none>"]=counts.get(row["args"][0] if row["args"] else "<none>",0)+1
    return result
 subprocess.run=record
 try:
    p=native/"tests/test_differential.py"
    spec=importlib.util.spec_from_file_location("original_m0_matrix",p);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(mod));assert r.wasSuccessful()
    runpy.run_path(str(native/"tests/test_successors.py"),run_name="__main__")
    runpy.run_path(str(native/"tests/test_money.py"),run_name="__main__")
 finally:subprocess.run=orig
print("RECORDED",sum(counts.values()),counts)
