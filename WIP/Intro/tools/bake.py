import re,numpy as np,time,ctypes as C
from PIL import Image
from scipy.spatial import cKDTree
import xatlas
t=time.time(); src=open('s.py').read(); exec(src[:src.index("import meshoptimizer as mo")])
def T(*a): print(*a,round(time.time()-t,1),flush=True)
to=lambda a:np.stack([a[:,0],-a[:,2],a[:,1]],1).astype(np.float32)
P=to(P)*1.83; N=to(N); U=U.astype(np.float32)
q=np.round(P/2e-5).astype(np.int64); kx=(q[:,0]+40000)*(1<<40)+(q[:,1]+40000)*(1<<20)+q[:,2]
_,first,inv=np.unique(kx,return_index=True,return_inverse=True); PW=P[first].copy(); IW=inv[I].astype(np.uint32); T('weld',len(PW))
s=np.clip((PW[:,2]-1.5)/.12,0,1)[:,None]; PS=(PW+np.array([0,0,0])).copy(); c=np.array([0,0,1.5],np.float32); PS=(c+(PW-c)*(1+1.1*s)).astype(np.float32)
from meshoptimizer import simplifier as S
f=S.lib.meshopt_simplify; Z=C.c_size_t; V=C.c_void_p; f.argtypes=[V,V,Z,V,Z,Z,Z,C.c_float,C.c_uint,V]; f.restype=Z
dst=np.zeros_like(IW); err=np.zeros(1,np.float32); IW=IW.copy(order='C')
r=f(dst.ctypes.data,IW.ctypes.data,len(IW),PS.ctypes.data,len(PS),12,62000*3,.05,0,err.ctypes.data); F=dst[:r].reshape(-1,3)
u,iv=np.unique(F,return_inverse=True); V0=PW[u]; F=iv.reshape(-1,3).astype(np.uint32); T('low',len(F),len(V0),err)
# drop degenerate
a,b,c_=V0[F[:,0]],V0[F[:,1]],V0[F[:,2]]; fn=np.cross(b-a,c_-a); F=F[np.linalg.norm(fn,axis=1)>1e-12]
tree=cKDTree(P); 
def look(img): im=np.asarray(Image.open(img).convert('RGB'),np.float32); h,w,_=im.shape; x=U[:,0]*w-.5; y=U[:,1]*h-.5; x0=np.floor(x).astype(int); y0=np.floor(y).astype(int); fx=(x-x0)[:,None]; fy=(y-y0)[:,None]; g=lambda i,j:im[np.clip(j,0,h-1),np.clip(i,0,w-1)]; return g(x0,y0)*(1-fx)*(1-fy)+g(x0+1,y0)*fx*(1-fy)+g(x0,y0+1)*(1-fx)*fy+g(x0+1,y0+1)*fx*fy
COL=look('tex1.jpg'); RM=look('tex2.jpg'); T('sampled')
_,i0=tree.query(V0,k=8); NL=N[i0].sum(1); NL/=np.linalg.norm(NL,axis=1,keepdims=True)
at=xatlas.Atlas(); at.add_mesh(V0,F,NL.astype(np.float32)); co=xatlas.ChartOptions(); co.max_iterations=2; co.normal_deviation_weight=1.2; po=xatlas.PackOptions(); po.resolution=2048; po.padding=6; at.generate(co,po)
vm,F2,uv=at[0]; V1=V0[vm]; N1=NL[vm]; T('atlas',at.width,at.height,at.chart_count,len(V1),at.utilization)
W=2048
# tangents
e1=V1[F2[:,1]]-V1[F2[:,0]]; e2=V1[F2[:,2]]-V1[F2[:,0]]; d1=uv[F2[:,1]]-uv[F2[:,0]]; d2=uv[F2[:,2]]-uv[F2[:,0]]; det=d1[:,0]*d2[:,1]-d2[:,0]*d1[:,1]; det[abs(det)<1e-14]=1e-14
tn=(e1*d2[:,1:2]-e2*d1[:,1:2])/det[:,None]; tn/=np.linalg.norm(tn,axis=1,keepdims=True)+1e-12; TV=np.zeros_like(V1); SG=np.zeros(len(V1))
for k in range(3): np.add.at(TV,F2[:,k],tn); np.add.at(SG,F2[:,k],np.sign(det))
TV-=N1*(TV*N1).sum(1,keepdims=True); TV/=np.linalg.norm(TV,axis=1,keepdims=True)+1e-9; SG=np.where(SG>=0,1.,-1.)
# rasterise
tri=np.full((W,W),-1,np.int32); BC=np.zeros((W,W,2),np.float32); px=uv*W
for k,(i,j,l) in enumerate(F2):
    A,B_,D=px[i],px[j],px[l]; x0,y0=np.floor(np.minimum(np.minimum(A,B_),D)-1).astype(int); x1,y1=np.ceil(np.maximum(np.maximum(A,B_),D)+1).astype(int); x0=max(x0,0);y0=max(y0,0);x1=min(x1,W);y1=min(y1,W)
    X,Y=np.meshgrid(np.arange(x0,x1)+.5,np.arange(y0,y1)+.5); dd=(B_[0]-A[0])*(D[1]-A[1])-(D[0]-A[0])*(B_[1]-A[1])
    if abs(dd)<1e-12: continue
    w1=((X-A[0])*(D[1]-A[1])-(D[0]-A[0])*(Y-A[1]))/dd; w2=((B_[0]-A[0])*(Y-A[1])-(X-A[0])*(B_[1]-A[1]))/dd; m=(w1>=-.02)&(w2>=-.02)&(w1+w2<=1.02)
    yy,xx=np.nonzero(m); tri[y0+yy,x0+xx]=k; BC[y0+yy,x0+xx]=np.stack([w1[m],w2[m]],1)
T('raster',(tri>=0).mean())
ys,xs=np.nonzero(tri>=0); k=tri[ys,xs]; b12=BC[ys,xs]; w=np.stack([1-b12.sum(1),b12[:,0],b12[:,1]],1)[:,:,None]; ix=F2[k]
pos=(V1[ix]*w).sum(1); n=(N1[ix]*w).sum(1); n/=np.linalg.norm(n,axis=1,keepdims=True); tt=(TV[ix]*w).sum(1); tt/=np.linalg.norm(tt,axis=1,keepdims=True)+1e-9; bt=np.cross(n,tt)*SG[ix[:,0]][:,None]
d,i=tree.query(pos,k=4,workers=-1); wt=1/(d+1e-5); wt=(wt/wt.sum(1,keepdims=True))[:,:,None]; T('query',d.max())
col=(COL[i]*wt).sum(1); rm=(RM[i]*wt).sum(1); hn=(N[i]*wt).sum(1); hn/=np.linalg.norm(hn,axis=1,keepdims=True)+1e-9
nt=np.stack([(hn*tt).sum(1),(hn*bt).sum(1),(hn*n).sum(1)],1); nt[:,2]=np.maximum(nt[:,2],.25); nt/=np.linalg.norm(nt,axis=1,keepdims=True)
from scipy import ndimage as nd
def out(v,fill,fn,alpha=None):
    im=np.zeros((W,W,v.shape[1]),np.float32); im[ys,xs]=v; _,(a,b)=nd.distance_transform_edt(tri<0,return_indices=True); im=im[a,b][::-1]; Image.fromarray(np.clip(im,0,255).round().astype(np.uint8),'RGBA' if v.shape[1]==4 else 'RGB').save(fn)
out(col,0,'Suit_BaseColor.png'); out(nt*127.5+127.5,0,'Suit_Normal.png')
met=rm[:,2:3]; sm=255-rm[:,1:2]; print('rough mean',rm.mean(0)); out(np.concatenate([met,met,met,sm],1),0,'Suit_MetallicSmoothness.png')
np.savez('suit.npz',V=V1,N=N1,UV=uv,F=F2); T('done')
