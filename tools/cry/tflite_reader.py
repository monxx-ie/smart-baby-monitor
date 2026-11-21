import struct, numpy as np
class FB:
    def __init__(s,b): s.b=b
    def u(s,o,f='<I'): return struct.unpack_from(f,s.b,o)[0]
    def root(s): return s.u(0)
    def field(s,tab,i):
        vt=tab-struct.unpack_from('<i',s.b,tab)[0]
        vs=s.u(vt,'<H')
        if 4+2*i>=vs: return None
        off=s.u(vt+4+2*i,'<H')
        return tab+off if off else None
    def ref(s,pos): return pos+s.u(pos)
    def vec(s,pos):  # returns (start,len) of vector at field pos
        v=s.ref(pos); return v+4,s.u(v)
    def tabvec(s,tab,i):
        p=s.field(tab,i)
        if p is None: return []
        st,n=s.vec(p); return [s.ref(st+4*k) for k in range(n)]
    def scalar(s,tab,i,f,default=0):
        p=s.field(tab,i); return default if p is None else s.u(p,f)
    def ivec(s,tab,i,f='<i',sz=4):
        p=s.field(tab,i)
        if p is None: return []
        st,n=s.vec(p); return list(struct.unpack_from('<%d%s'%(n,f[1]),s.b,st))
    def bvec(s,tab,i):
        p=s.field(tab,i)
        if p is None: return b''
        st,n=s.vec(p); return bytes(s.b[st:st+n])
def load(path):
    b=open(path,'rb').read(); fb=FB(b); m=fb.root()
    opcodes=[]
    for oc in fb.tabvec(m,1):
        dep=fb.scalar(oc,0,'<b'); code=fb.scalar(oc,3,'<i',0)
        opcodes.append(max(dep,code))
    sg=fb.tabvec(m,2)[0]
    buffers=[fb.bvec(t,0) for t in fb.tabvec(m,4)]
    tensors=[]
    for t in fb.tabvec(sg,0):
        shape=fb.ivec(t,0); typ=fb.scalar(t,1,'<b'); buf=fb.scalar(t,2,'<I')
        q=fb.field(t,4); scale=[];zp=[];qdim=0
        if q is not None:
            qt=fb.ref(q); scale=fb.ivec(qt,2,'<f'); zp=fb.ivec(qt,3,'<q'); qdim=fb.scalar(qt,6,'<i')
        nb=fb.field(t,3); name=''
        if nb is not None:
            st,n=fb.vec(nb); name=bytes(b[st:st+n]).decode()
        tensors.append(dict(shape=shape,type=typ,buf=buf,scale=scale,zp=zp,qdim=qdim,name=name,data=buffers[buf]))
    ops=[]
    for o in fb.tabvec(sg,3):
        ops.append(dict(code=opcodes[fb.scalar(o,0,'<I')],inputs=fb.ivec(o,1),outputs=fb.ivec(o,2),
                        opt_type=fb.scalar(o,3,'<B'),opt=fb.field(o,4) and fb.ref(fb.field(o,4)),fb=fb))
    return dict(tensors=tensors,ops=ops,inputs=fb.ivec(sg,1),outputs=fb.ivec(sg,2),fb=fb)
