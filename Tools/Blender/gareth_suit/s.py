import json,struct,numpy as np,time
t=time.time()
b=np.memmap('/mnt/user-data/uploads/gareth_williams2.glb','u1','r'); n=struct.unpack('<I',bytes(b[12:16]))[0]; j=json.loads(bytes(b[20:20+n])); B=28+n
def acc(i):
    a=j['accessors'][i]; v=j['bufferViews'][a['bufferView']]; o=B+v.get('byteOffset',0)+a.get('byteOffset',0)
    d={5126:'<f4',5125:'<u4',5123:'<u2'}[a['componentType']]; c={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']]
    assert not v.get('byteStride') or v['byteStride']==np.dtype(d).itemsize*c
    return np.frombuffer(b[o:o+a['count']*c*np.dtype(d).itemsize],d).reshape(-1,c) if c>1 else np.frombuffer(b[o:o+a['count']*np.dtype(d).itemsize],d)
p=j['meshes'][0]['primitives'][0]; P=acc(p['attributes']['POSITION']); N=acc(p['attributes']['NORMAL']); U=acc(p['attributes']['TEXCOORD_0']); I=acc(p['indices']).astype(np.uint32)
for k,im in enumerate(j['images']):
    v=j['bufferViews'][im['bufferView']]; open(f'tex{k}.jpg','wb').write(bytes(b[B+v.get('byteOffset',0):][:v['byteLength']])); print(k,im.get('name'))
import meshoptimizer as mo, inspect
print([x for x in dir(mo) if 'simpl' in x.lower()])

import ctypes as C
from meshoptimizer import simplifier as S
f=S.lib.meshopt_simplifyWithAttributes; Z=C.c_size_t; V=C.c_void_p
f.argtypes=[V,V,Z,V,Z,Z,V,Z,V,Z,V,Z,C.c_float,C.c_uint,V]; f.restype=Z
A=np.concatenate([N,U],1).astype(np.float32); I=I.copy(); Q=P.astype(np.float32).copy(); W=np.array([.2,.2,.2,1,1],np.float32); dst=np.zeros_like(I); err=np.zeros(1,np.float32); L=np.zeros(len(P),np.uint8)
p_=lambda a:a.ctypes.data
r=f(p_(dst),p_(I),len(I),p_(Q),len(Q),12,p_(A),20,p_(W),5,p_(L),66000*3,.05,0,p_(err))
I2=dst[:r].copy(); u,inv=np.unique(I2,return_inverse=True)
print('tris',r//3,'v',len(u),err,time.time()-t)
np.savez('low.npz',P=P[u],N=N[u],U=U[u],F=inv.reshape(-1,3))
