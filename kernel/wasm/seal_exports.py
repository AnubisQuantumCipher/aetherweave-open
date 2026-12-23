from pathlib import Path
import sys
MAGIC=b"\x00asm\x01\x00\x00\x00"
EXPECTED={b"aw_turn_check",b"aw_transfer_check",b"aw_advance_field",b"aw_collect_field",b"aw_money_post_field",b"aw_money_move_field",b"aw_money_borrow_field"}
def read_u32(data,pos):
    v=0
    for shift in (0,7,14,21,28):
        if pos>=len(data):raise ValueError("truncated LEB128")
        x=data[pos];pos+=1;v|=(x&127)<<shift
        if x<128:
            if v>0xffffffff:raise ValueError("u32 overflow")
            return v,pos
    raise ValueError("LEB128 overflow")
def encode_u32(v):
    if not 0<=v<=0xffffffff:raise ValueError("not u32")
    b=bytearray()
    for _ in range(5):
        x=v&127;v>>=7;b.append(x|(128 if v else 0))
        if not v:return bytes(b)
    raise ValueError("overflow")
def sections(data):
    if not data.startswith(MAGIC):raise ValueError("bad Wasm header")
    pos=len(MAGIC); parsed=[]
    while pos<len(data):
        start=pos; kind=data[pos];pos+=1
        size,pos=read_u32(data,pos);end=pos+size
        if end>len(data):raise ValueError("invalid section size")
        parsed.append((kind,data[start:end],data[pos:end]));pos=end
    return parsed
def seal(data):
    parts=sections(data)
    if sum(k==7 for k,_,_ in parts)!=1 or any(k==2 for k,_,_ in parts):raise ValueError("imports or invalid export table")
    out=bytearray(MAGIC)
    for kind,raw,payload in parts:
        if kind!=7:out+=raw;continue
        n,pos=read_u32(payload,0);seen=set();selected=[]
        if n!=10:raise ValueError("unexpected original export count")
        extra={b"memory":2,b"__gnat_last_chance_handler":0,b"system__assertions__raise_assert_failure":0}
        for _ in range(n):
            st=pos;size,pos=read_u32(payload,pos);name=payload[pos:pos+size];pos+=size
            if pos>=len(payload) or name in seen:raise ValueError("bad export")
            seen.add(name);typ=payload[pos];pos+=1;_,pos=read_u32(payload,pos)
            if name in EXPECTED:
                if typ!=0:raise ValueError("nonfunction ABI")
                selected.append(payload[st:pos])
            elif extra.get(name)!=typ:raise ValueError("unexpected export")
        if pos!=len(payload) or seen!=EXPECTED|set(extra):raise ValueError("incomplete export table")
        body=encode_u32(len(selected))+b"".join(selected)
        out+=bytes([7])+encode_u32(len(body))+body
    sealed=bytes(out)
    assert [raw for kind,raw,_ in sections(data) if kind!=7]==[raw for kind,raw,_ in sections(sealed) if kind!=7]
    return sealed
if __name__=="__main__":
    src,dst=map(Path,sys.argv[1:]);dst.write_bytes(seal(src.read_bytes()))
