"""Prepare only synthetic founder-death cards for actual hosted verification."""
import gzip,hashlib,json,sys
from pathlib import Path
from engine_case import validate_portable
root=Path(sys.argv[1]);rows=[json.loads(l) for l in (root/'audit.jsonl').read_text().splitlines()]
out=[]
for seed in range(571001,571013):
 rs=[x for x in rows if x['seed']==seed and 'rev' in x];i=next(i for i,x in enumerate(rs) if x['stage']=='ended')
 death=rs[i];cp=gzip.open(root/f'death-{seed}.gz','rt').read()
 assert hashlib.sha256(cp.encode()).hexdigest()==death['sha']
 out.append(dict(seed=seed,death=death,card=validate_portable(cp,death['rev']),checkpoint=cp,steps=rs[i+1:]))
print(json.dumps(out,ensure_ascii=False,separators=(',',':')))
