from pathlib import Path
import subprocess as sp,struct,hashlib
def sha(b):return hashlib.sha256(b).hexdigest()
b=Path("gh.rpm").read_bytes()
assert sha(b)=="c2add3b9590457c9bdecced5d24674cb39bacf8dd7fcad702c18a692be3020ea"
assert sha(Path("copr.key").read_bytes())=="c4b19dbcde380e12dacf6e52338e1f859caefdbc52852ffbb7f586f3272aea85"
def read(h):
 assert b[h:h+4]==bytes.fromhex("8eade801")
 n,l=struct.unpack_from(">II",b,h+8);start=h+16+16*n;tags={}
 for i in range(n):
  t,k,s,q=struct.unpack_from(">IIII",b,h+16+16*i)
  if k==7:tags[t]=b[start+s:start+s+q]
  if k in [6,8]:tags[t]=b[start+s:start+l].split(b"\0",q)[:q]
 return start+l,tags
offset,sigs=read(96);h=8*((offset+7)//8);j,header=read(h)
for t,what in [(268,b[h:j]),(1002,b[h:])]:
 Path("rpm.sig").write_bytes(sigs[t]);Path("rpm.content").write_bytes(what)
 r=sp.run(["sqv","--keyring=copr.key","--signature-file=rpm.sig","rpm.content"],capture_output=True,text=True)
 print("signature",t,r.returncode,r.stdout,r.stderr);r.check_returncode()
 assert "2D0A1E86AC364E1CA18B4791DC46EC86EE4B80FC" in r.stdout
assert sha(b[h:j]).encode()==sigs[273][0]
assert sha(b[j:]).encode()==header[5092][0]
print("header",sha(b[h:j]),"payload",sha(b[j:]))
assert header[1125]==[b'zstd']
data=sp.run(["zstd","--decompress","--stdout","-q"],input=b[j:],capture_output=True,check=True).stdout
assert sha(data).encode()==header[5097][0]
pos=0
while True:
 assert data[pos:pos+6]==b'070701'
 a=[int(data[pos+6+i*8:pos+14+i*8],16) for i in range(13)]
 mode,length,size=a[1],a[6],a[11];pos+=110;name=data[pos:pos+size-1].decode()
 if name=='TRAILER!!!':break
 pos=(pos+size+3)&~3;content=data[pos:pos+length];pos=(pos+length+3)&~3
 assert name.startswith('./usr/') and '..' not in Path(name).parts
 path=Path('rpm')/name
 if mode&0o170000==0o100000:
  path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(content)
  if mode&0o111:path.chmod(0o700)
