import struct
def parse(b):
    assert b[:4]==b'\x7fELF' and b[4]==2 and b[5]==1
    e_shoff=struct.unpack_from('<Q',b,0x28)[0]
    e_phoff=struct.unpack_from('<Q',b,0x20)[0]
    e_phentsize,e_phnum,e_shentsize,e_shnum,e_shstrndx=struct.unpack_from('<HHHHH',b,0x36)
    ph=[]
    for i in range(e_phnum):
        o=e_phoff+i*e_phentsize
        t,fl,off,va,pa,fs,ms,al=struct.unpack_from('<IIQQQQQQ',b,o)
        ph.append((t,off,va,fs))
    def v2o(va):
        for t,off,pva,fs in ph:
            if t==1 and pva<=va<pva+fs: return off+va-pva
    sh=[]
    for i in range(e_shnum):
        o=e_shoff+i*e_shentsize
        sh.append(struct.unpack_from('<IIQQQQIIQQ',b,o))
    dyn=None
    for t,off,va,fs in ph:
        if t==2: dyn=(off,fs)
    res=dict(needed=[],soname=None,runpath=[],rpath=[],interp=None)
    if dyn:
        ents=[];strtab=None
        for i in range(dyn[1]//16):
            tag,val=struct.unpack_from('<qQ',b,dyn[0]+i*16)
            if tag==0:break
            ents.append((tag,val))
            if tag==5: strtab=val
        so=v2o(strtab)
        def s(o):
            a=so+o;return b[a:b.index(b'\0',a)].decode()
        for tag,val in ents:
            if tag==1: res['needed'].append(s(val))
            elif tag==14: res['soname']=s(val)
            elif tag==29: res['runpath'].append(s(val))
            elif tag==15: res['rpath'].append(s(val))
    for t,off,va,fs in ph:
        if t==3: res['interp']=b[off:off+fs].rstrip(b'\0').decode()
    # dynsym
    syms=[]
    for s_ in sh:
        if s_[1]==11: # DYNSYM
            strsec=sh[s_[6]]
            for i in range(s_[5]//24):
                nm,info,oth,shndx,val,sz=struct.unpack_from('<IBBHQQ',b,s_[4]+i*24)
                a=strsec[4]+nm
                name=b[a:b.index(b'\0',a)].decode('latin1')
                syms.append((name,shndx!=0,info>>4))
    res['dynsyms']=syms
    res['has_symtab']=any(s_[1]==2 for s_ in sh)
    return res
