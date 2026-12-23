"""Add exactly one reviewed custom profile section, changing no original bytes."""
from pathlib import Path
import hashlib
import sys
from seal_exports import sections, encode_u32

PIN_SCALAR = "1bb908005f15d465970085e2a8fdb952897a6504b13690f9cc846f6d9ebdb4e9"
PIN_TAGGED = "b53ba6c720115e2bbf6080360b1dcf7a8a10f2f7cd4af52bdbce0a0063d81d80"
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
