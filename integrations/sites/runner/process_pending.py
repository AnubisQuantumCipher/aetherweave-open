"""Process only explicitly queued turns against the private Site, never autoplay.
Read credentials from a hidden prompt; output summaries, not save contents.
"""
import argparse,base64,getpass,hashlib,json,os,subprocess,sys,urllib.request,urllib.parse,urllib.error
from pathlib import Path
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def require(ok,msg):
    if not ok:raise ValueError(msg)
def recover_key(path,token,site_id):
    r=json.loads(path.read_text())
    require(r["format"]=="aetherweave-private-runner-recovery-v1" and r["site_id"]==site_id,"Wrong key recovery envelope")
    b64=lambda k:base64.b64decode(r[k],validate=True)
    info=("AetherWeave private runner key v1:"+site_id).encode()
    k=HKDF(algorithm=hashes.SHA256(),length=32,salt=b64("salt"),info=info).derive(token.encode())
    return load_pem_private_key(AESGCM(k).decrypt(b64("nonce"),b64("ciphertext"),info),password=None)

def main():
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);p.add_argument("--site-id",required=True);p.add_argument("--game-root",type=Path,required=True)
    p.add_argument("--key",type=Path);p.add_argument("--recovery",type=Path);p.add_argument("--checkpoint-out",type=Path);p.add_argument("--max-jobs",type=int,default=1)
    p.add_argument("--read-only",action="store_true")
    a=p.parse_args();u=urllib.parse.urlsplit(a.site)
    require(u.scheme=="https" and u.hostname and u.hostname.endswith(".chatgpt.site") and not u.username and not u.password and u.path in ("","/") and not u.query and not u.fragment,"Use the exact private ChatGPT Site origin")
    require(bool(a.key)!=bool(a.recovery),"Supply exactly one runner key or encrypted recovery file")
    require(1<=a.max_jobs<=10,"Bound job count")
    token=getpass.getpass("Site service token (hidden): ")
    key=load_pem_private_key(a.key.read_bytes(),password=None) if a.key else recover_key(a.recovery,token,a.site_id)
    sign=lambda s:base64.b64encode(key.sign(s.encode())).decode()
    url=a.site.rstrip("/")+"/runner"
    def service(inp):
        raw=json.dumps(inp,ensure_ascii=False,separators=(",",":"))
        data=json.dumps({"payload":raw,"signature":sign("aetherweave/service/v1\n"+raw)},ensure_ascii=False,separators=(",",":")).encode()
        require(len(data)<=1_500_000,"Request too large; do not truncate")
        req=urllib.request.Request(url,data=data,headers={"Content-Type":"application/json","OAI-Sites-Authorization":"Bearer "+token})
        try:
            with urllib.request.urlopen(req,timeout=40) as r:
                body=json.loads(r.read(1_800_001))
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Site refused runner request (HTTP {e.code})") from None
        require(body.get("ok") is True,"Site runner action failed")
        return body["result"]
    jobs=service({"method":"list_pending"})["jobs"]
    print("Pending explicit game actions:",len(jobs),flush=True)
    committed=[]
    if not a.read_only:
        for j in jobs[:a.max_jobs]:
            inp=service({"method":"job_input","job_id":j["job_id"]})
            code=Path(__file__).with_name("execute.py")
            proc=subprocess.run([sys.executable,"-B",str(code),"--game-root",str(a.game_root.resolve())],input=json.dumps(inp).encode(),stdout=subprocess.PIPE,check=True,timeout=60)
            raw=proc.stdout.decode().strip();out=json.loads(raw)
            result=service({"method":"job_commit","job_id":j["job_id"],"engine_payload":raw,"engine_signature":sign("aetherweave/commit/v1\n"+raw)})
            require(result["status"]=="completed" and result["revision"]==j["base_revision"]+1 and result["checkpoint_sha256"]==hashlib.sha256(out["checkpoint"].encode()).hexdigest(),"Unexpected turn commit result")
            card=out["card"];committed.append({"action":j["action"],"revision":card["revision"],"name":card["name"],"year":card["year"],"age":card["age"],"story":card["story"]})
    if a.checkpoint_out:
        value=service({"method":"latest_checkpoint"})
        require(hashlib.sha256(value["checkpoint"].encode()).hexdigest()==value["checkpoint_sha256"],"Hosted checkpoint fingerprint mismatch")
        fd=os.open(a.checkpoint_out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:json.dump(value,f,ensure_ascii=False,separators=(",",":"))
        print("Checkpoint readback verified:",value["revision"],value["checkpoint_sha256"],flush=True)
    print(json.dumps({"committed":committed,"pending_seen":len(jobs)},ensure_ascii=False))
if __name__=="__main__":main()
