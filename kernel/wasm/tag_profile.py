"""Add exactly one reviewed custom profile section, changing no original bytes."""
from pathlib import Path
import hashlib
import sys
from seal_exports import sections, encode_u32

PIN_SCALAR = "663fce543083ede432d25c4c4c4206975a63a9f15396c19b2d01917ff9a66526"
PIN_TAGGED = "094e136fa41328fcafe06d1c1f64a140ca6a5928afba12bc2d8faee53814ce85"
NAME = b"aetherweave.authority.profile"

def tag(raw: bytes, meta: bytes) -> bytes:
    payload = encode_u32(len(NAME)) + NAME + meta
    tagged = raw + b"\0" + encode_u32(len(payload)) + payload
    if sections(tagged)[:-1] != sections(raw):
        raise ValueError("altered pre-existing sections")
    return tagged

if __name__ == "__main__":
    src, dst = map(Path, sys.argv[1:])
    raw = src.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN_SCALAR:
        raise SystemExit("unqualified scalar module")
    meta = Path(__file__).with_name("profile-meta.txt").read_bytes().removesuffix(b"\n")
    tagged = tag(raw, meta)
    if hashlib.sha256(tagged).hexdigest() != PIN_TAGGED:
        raise SystemExit("unqualified tagged module")
    dst.write_bytes(tagged)
