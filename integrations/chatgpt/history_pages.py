"""Bounded immutable checkpoint pages. All offsets refer to the original log."""
import base64
import hashlib
import json
import zlib

PAGE = 131072
MAX_PAGES = 24
LIMIT = PAGE * MAX_PAGES
STORED = 1100000
PREFIX = '{"archive":"aw-pages-1",'


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def index_of(checkpoint):
    outer = json.loads(checkpoint)
    log = json.loads(outer["active"])["world"]["event_log"]
    if len(log) > 20000:
        raise ValueError("Event index exhausted")
    years = {}
    for i, event in enumerate(log):
        y = event["year"]
        if type(y) is not int:
            raise ValueError("Invalid event year")
        years.setdefault(str(y), []).append(i)
    return years


def pack(checkpoint):
    raw = checkpoint.encode()
    if not 0 < len(raw) <= LIMIT:
        raise ValueError("Expanded archive limit")
    pages = []
    for offset in range(0, len(raw), PAGE):
        chunk = raw[offset:offset+PAGE]
        pages.append([offset, sha(chunk), base64.b64encode(zlib.compress(chunk, 6)).decode()])
    result = encode(dict(archive="aw-pages-1", size=len(raw), digest=sha(raw),
                         years=index_of(checkpoint), pages=pages))
    if len(result.encode()) > STORED:
        raise ValueError("Stored archive limit")
    return result


def unpack(checkpoint):
    if type(checkpoint) is not str or len(checkpoint.encode()) > STORED:
        raise ValueError("Invalid stored size")
    if not checkpoint.startswith(PREFIX):
        return checkpoint
    doc = json.loads(checkpoint)
    if (set(doc) != {"archive","size","digest","years","pages"}
            or encode(doc) != checkpoint or type(doc["size"]) is not int
            or not 0 < doc["size"] <= LIMIT or type(doc["pages"]) is not list
            or len(doc["pages"]) != (doc["size"]+PAGE-1)//PAGE):
        raise ValueError("Invalid page manifest")
    raw = bytearray()
    for pos, digest, payload in doc["pages"]:
        if type(pos) is not int or pos != len(raw) or type(payload) is not str:
            raise ValueError("Invalid page offset")
        stream = zlib.decompressobj()
        chunk = stream.decompress(base64.b64decode(payload, validate=True), PAGE+1)
        if (not stream.eof or stream.unused_data or stream.unconsumed_tail
                or len(chunk) != min(PAGE,doc["size"]-pos) or sha(chunk) != digest):
            raise ValueError("Invalid archive page")
        raw.extend(chunk)
    result = raw.decode()
    if sha(raw) != doc["digest"] or encode(index_of(result)) != encode(doc["years"]):
        raise ValueError("Invalid archive or historical index")
    return result


def rebase(checkpoint):
    outer = json.loads(unpack(checkpoint))
    active = json.loads(outer["active"])
    if active["revision"] != 1000:
        raise ValueError("Renew only at revision exhaustion")
    slots = json.loads(outer["paused"])["lives"] if outer["paused"] else {}
    lives = {str(i):dict(slots[k],revision=i)
             for i,k in enumerate(sorted(slots,key=int),1)}
    active["revision"] = len(lives)+1
    return pack(encode(dict(active=encode(active),paused=encode(dict(lives=lives)) if lives else None)))
