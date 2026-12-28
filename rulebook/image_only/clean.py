# usage: py clean.py <書代號> [頁…]  原圖 → <b>/clean/pNN.png（原尺寸）、chk/cl_<b>_NN.jpg（原|清）
import sys,importlib,os,glob,json
import numpy as np,cv2
from multiprocessing import Pool
def med(a,k):
    p=k//2+1; b=cv2.copyMakeBorder(a,p,p,p,p,cv2.BORDER_REFLECT_101); return cv2.medianBlur(b,k)[p:-p,p:-p]
def run(q):
    b,p=q; M=importlib.import_module('c_'+b); S=cv2.imread(f'{b}/p{p:02d}.jpeg'); O=S.copy(); H,W=S.shape[:2]; touched=np.zeros((H,W),bool)
    WD=json.load(open(f'{b}/p{p:02d}_w.json',encoding='utf-8'))
    for e in M.P[p]:
        if e.get('noclean'): continue
        for r in e.get('clean',[e['r']]):
            g=e.get('g',9 if e['c']=='h1' else 5)
            if 'clean' not in e and e['c'] in('b','n','e','c','d','bx') and not e.get('notight'):      # 依 OCR 的字縮到文字右緣，不碰框線、插圖
                q=[w for w in WD if w['c']>5 and r[0]-4<w['x']+w['w']/2<r[2]+4 and r[1]-4<w['y']+w['h']/2<r[3]+4]
                if len(q)>4: r=[r[0],r[1],min(r[2],max(w['x']+w['w'] for w in q if w['w']<420)+9),r[3]]
            x0,y0,x1,y1=[int(v) for v in r]; gt=min(g,5); x0=max(0,x0-gt);y0=max(0,y0-gt);x1=min(W,x1+gt);y1=min(H,y1+g)
            C=S[y0:y1,x0:x1]; big=e['c'] in('h1','cv'); k=e.get('k',121 if big else 61); k=min(k,2*min(C.shape[:2])-3|1); k=k|1
            B=med(C,k); dl=(C.astype(int)-B.astype(int)); L=dl@np.array([.114,.587,.299]); L=L if e.get('light') else -L
            mx=np.abs(dl).max(2); th=e.get('th',13); sign=(L>th)
            m=sign|((mx>34)&(L>4)); m=m.astype(np.uint8); n,lab,st,_=cv2.connectedComponentsWithStats(m,connectivity=8); keep=np.ones(n,bool); keep[st[:,4]<3]=False
            prot=np.zeros(n,bool); hh,ww=m.shape
            if e['c'] in('b','n','e','c','d','bx') and not e.get('noprot'):      # 框線（很長的線段）保留
                prot=((st[:,3]>64)|(st[:,2]>240))&((st[:,0]<=2)|(st[:,1]<=2)|(st[:,0]+st[:,2]>=ww-2)|(st[:,1]+st[:,3]>=hh-2)); prot[0]=False
            keep[0]=False; keep&=~prot; PR=cv2.dilate(prot[lab].astype(np.uint8),np.ones((5,5),np.uint8))>0; m=keep[lab].astype(np.uint8)
            if e.get('art'): m=(C.min(2)>e.get('wt',118)).astype(np.uint8); m=cv2.dilate(m,np.ones((3,3),np.uint8))
            m0=m; m=cv2.dilate(m0,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(7,7)))>0; m|=(cv2.dilate(m0,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(17,17)))>0)&(cv2.dilate((mx>6).astype(np.uint8),np.ones((3,3),np.uint8))>0)&(not e.get('art'))
            yy,xx=np.mgrid[y0:y1,x0:x1]
            if e.get('sh') and 'clean' not in e:       # 斜邊文字區：每段起始 y 以下的 x 範圍
                ok=np.zeros_like(m); sh=sorted(e['sh'])
                for i,(ys,a,c) in enumerate(sh):
                    ye=sh[i+1][0] if i+1<len(sh) else 1e9
                    ok|=(yy>=ys-g)&(yy<ye-g)&(xx>=a-g)&(xx<=c+g)
                m&=ok
            flat=(not e.get('light')) and np.median(B)>=251 and (B.min(2)>=247).mean()>.97
            if flat: m=np.ones_like(m)
            ign=PR.copy(); m&=~PR
            for h in e.get('hole',[]): t=(xx>=h[0])&(xx<h[2])&(yy>=h[1])&(yy<h[3]); m&=~t; ign|=t
            for h in e.get('wipe',[]): t=(xx>=h[0])&(xx<h[2])&(yy>=h[1])&(yy<h[3]); m|=t
            if e.get('art'): F=cv2.inpaint(C,m.astype(np.uint8),7,cv2.INPAINT_TELEA).astype(np.float32)
            elif flat: F=np.broadcast_to(np.median(C.reshape(-1,3),0),C.shape).astype(np.float32)
            else:
                w=(~(m|ign)).astype(np.float32); F=None; Cf=C.astype(np.float32); acc=np.zeros_like(Cf); done=np.zeros(m.shape,np.float32)
                for sg in (4,10,28,80):
                    n=cv2.GaussianBlur(w,(0,0),sg,borderType=cv2.BORDER_REFLECT); v=cv2.GaussianBlur(Cf*w[...,None],(0,0),sg,borderType=cv2.BORDER_REFLECT)/np.maximum(n,1e-4)[...,None]
                    a=np.clip(n/.25,0,1)*(1-done); acc+=v*a[...,None]; done+=a
                acc/=np.maximum(done,1e-3)[...,None]; F=acc
                hp=Cf-cv2.GaussianBlur(Cf*w[...,None],(0,0),3)/np.maximum(cv2.GaussianBlur(w,(0,0),3),1e-3)[...,None]; good=cv2.erode(w,np.ones((3,3)))>0
                sd=hp[good&(np.abs(hp).max(2)<9)]
                if len(sd)>50: rs=np.random.default_rng(1); nz=sd[rs.integers(0,len(sd),m.size)].reshape(F.shape); F=F+cv2.GaussianBlur(nz,(0,0),.6)*1.0
            a=cv2.GaussianBlur(m.astype(np.float32),(0,0),.7)[...,None]; a[m]=1
            if e.get('hole'): a[ign]=0
            S[y0:y1,x0:x1]=np.clip(C*(1-a)+F*a+.5,0,255).astype(np.uint8); touched[y0:y1,x0:x1]=True
    for x0,y0,x1,y1,dx in getattr(M,'POST',{}).get(p,[]): S[y0:y1,x0:x1]=S[y0:y1,x0+dx:x1+dx].copy(); touched[y0:y1,x0:x1]=True
    os.makedirs(b+'/clean',exist_ok=True); cv2.imwrite(f'{b}/clean/p{p:02d}.png',S)
    out=(np.abs(S.astype(int)-O).max(2)>0)&~touched
    os.makedirs('chk',exist_ok=True); cv2.imwrite(f'chk/cl_{b}_{p:02d}.jpg',np.hstack([O,S]) if W<2600 else np.vstack([O,S]),[1,88]); return p,int(out.sum())
if __name__=='__main__':
    b=sys.argv[1]; pp=[int(x) for x in sys.argv[2:]] or list(importlib.import_module('c_'+b).P)
    with Pool(6) as P: print(P.map(run,[(b,p) for p in pp],1))
