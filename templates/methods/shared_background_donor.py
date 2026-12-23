# 去英文（含文字後方的黑色陰影）：10 張圖板共用同一張星空 → 對位後用別頁同位置的真實背景補回
import cv2,numpy as np,sys,json,os,warnings; warnings.simplefilter('ignore'); S=sys.argv[1]; sys.path.insert(0,S)
from common import *
box=json.load(open(S+'/box.json')); reg=json.load(open(S+'/reg.json')); P=list(range(1,11)); K=lambda n:cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(n,n))
gb=lambda a,s:cv2.GaussianBlur(a,(0,0),s)
raw=[];R=[];ow=[];inn=[]
for i in P:
    d=cv2.imread(f'{S}/desk/p{i}.png'); x,y,_,_=box[str(i)]; b=d[y:y+H,x:x+W]; raw.append(b); M=np.float32(reg[str(i)])
    R.append(cv2.warpAffine(b,M,(W,H),flags=cv2.INTER_LANCZOS4,borderMode=cv2.BORDER_REPLICATE))
    o=np.zeros((H,W),np.uint8)
    for (a,c,e,f) in OBS[i]: o[c-4:f+4,a-4:e+4]=1
    ow.append(cv2.warpAffine(o,M,(W,H),flags=cv2.INTER_NEAREST)>0)
# 圖板內部（切角、外緣不算）：所有頁共用的八角形，內縮
inner=np.zeros((H,W),np.uint8); cut=118; x0,y0,x1,y1=46,14,3158,1554
cv2.fillPoly(inner,[np.int32([[x0+cut-20,y0],[x1-cut,y0],[x1,y0+cut-20],[x1,y1-cut],[x1-cut,y1],[x0+cut-20,y1],[x0,y1-cut],[x0,y0+cut-20]])],1)
lo=np.stack([r.min(2) for r in R])
lm=np.stack([np.where(o,255,cv2.dilate(l,K(3))) for l,o in zip(lo,ow)]).min(0)
pr=(lm>75).astype(np.uint8); n,l,st,_=cv2.connectedComponentsWithStats(pr); good=[]
yy,xx=np.mgrid[-26:27,-26:27]; ring=(xx**2+yy**2>15**2)
for q in range(1,n):
    if st[q,4]<14 or st[q,2]>=34 or st[q,3]>=34: continue
    cx,cy=int(st[q,0]+st[q,2]/2),int(st[q,1]+st[q,3]/2)
    if cx<30 or cy<30 or cx>W-30 or cy>H-30: good.append(q); continue
    sl=(slice(cy-26,cy+27),slice(cx-26,cx+27))
    if any((not ow[p][sl].any()) and ((lo[p][sl]>75)&ring).sum()<8 for p in range(10)): good.append(q)     # 至少一頁是孤立亮點＝星星，不是文字剛好重疊
print('stars',len(good)); star=cv2.dilate(np.isin(l,good).astype(np.uint8),K(9))
txt=[];V=[]
for k in range(10):
    m=((lo[k]>75)&(star==0)&(inner>0)).astype(np.uint8); n,l,st,_=cv2.connectedComponentsWithStats(m,connectivity=8)
    t=np.isin(l,[q for q in range(1,n) if (st[q,3]>=12 or st[q,2]>=12)]).astype(np.uint8); t[ow[k]]=0
    near=cv2.dilate(t,np.ones((21,21),np.uint8)); t|=(np.isin(l,np.unique(l[(near>0)&(m>0)]))&(l>0)).astype(np.uint8); t[ow[k]]=0
    txt.append(t); V.append((cv2.dilate(t,K(9))==0)&~ow[k]&(inner>0))
I=np.stack(R).astype(np.float32); V=np.stack(V); dist=[cv2.distanceTransform(1-t,cv2.DIST_L2,5) for t in txt]
G=8; gh,gw=H//G,W//G
def cells(a): return a[:gh*G,:gw*G].reshape((gh,G,gw,G)+a.shape[2:])
def cellmed(x,ok,mn=14):
    y=cells(np.where(ok[...,None],x,np.nan)).transpose(0,2,1,3,4).reshape(gh,gw,G*G,3); m=np.nanmedian(y,2); m[cells(ok).sum((1,3))<mn]=np.nan; return m.astype(np.float32)
def fill(m,sig,th=.15):
    ok=np.isfinite(m[...,0]).astype(np.float32); a=np.nan_to_num(m).astype(np.float32); out=np.zeros_like(a); done=np.zeros(ok.shape,np.float32)
    for s in sig:
        n=gb(ok,s); v=gb(a*ok[...,None],s)/(n[...,None]+1e-6); t=np.clip(n/th,0,1)*(1-done); out+=v*t[...,None]; done+=t
    return out/np.maximum(done,1e-6)[...,None]
def full(g): u=cv2.resize(g.astype(np.float32),(gw*G,gh*G),interpolation=cv2.INTER_CUBIC); return cv2.copyMakeBorder(u,0,H-gh*G,0,W-gw*G,cv2.BORDER_REPLICATE)
# 六角格線顏色：取外圈沒有文字的格線像素，高通後做 rank-1 分解
hp=np.stack([x-cv2.medianBlur(x.astype(np.uint8),31).astype(np.float32) for x in I]); ring=np.zeros((H,W),bool); ring[150:1420,50:112]=1; ring[150:1420,3090:3150]=1; ring&=V.all(0)&(star==0)
line=ring&(np.median(hp.max(3),0)>10); C=np.stack([np.median(hp[p][line],0) for p in range(10)]).astype(np.float32); print('line px',line.sum()); print(C.round(0).tolist()); C/=np.sqrt((C**2).sum(1).mean()); h=np.zeros((H,W),np.float32)
for rnd in range(3):
    Hc=[h[...,None]*C[p] for p in range(10)]
    cm=np.stack([cellmed(I[p]-Hc[p],V[p]&(dist[p]>34)&(star==0)) for p in range(10)]); off=np.zeros_like(cm)
    for it in range(5):
        T=fill(np.nanmedian(cm-off,0),(2,4,8,16,40))
        for p in range(10): off[p]=fill(cm[p]-T,(12,25,60,150))
    # 逐頁把陰影調亮到共同底色 T
    J=[]
    for p in range(10):
        L=cellmed(I[p]-Hc[p],V[p]&(star==0),6); L=fill(L,(.8,1.6,3,6,20),.25)
        g=np.clip((T+off[p]+4)/(L+4),.7,3); J.append((I[p]-Hc[p]+4)*full(g)-4-full(off[p])+Hc[p])
    J=np.stack(J); w=V.astype(np.float32)
    for it in range(4):
        n=w.sum(0)+1e-6; sC=np.tensordot(w,C,(0,0)); sI=np.einsum('phw,phwc->hwc',w,J); cc=np.einsum('phw,p->hw',w,(C**2).sum(1)); ic=np.einsum('phw,phwc,pc->hw',w,J,C)
        h=(ic-(sC*sI).sum(2)/n)/(cc-(sC**2).sum(2)/n+2.)*(n>1.5); h=gb(h,1.0)
        hb=cv2.resize(cv2.medianBlur(cv2.resize(h,None,fx=.25,fy=.25,interpolation=cv2.INTER_AREA).astype(np.float32),5),(W,H)); hb=gb(hb,12)
        h=h-np.minimum(np.abs(hb),np.abs(h))*np.sign(h)*(np.sign(hb)==np.sign(h)); h=np.sign(h)*np.maximum(np.abs(h)-2.0,0)   # 沒有六角格線的地方歸零
        Sg=(sI-h[...,None]*sC)/n[...,None]
        for p in range(10): w[p]=V[p]/(1+(np.abs(J[p]-Sg-h[...,None]*C[p]).max(2)/10)**2)
    z=((V.sum(0)==0)&(inner>0)).astype(np.uint8); print('round',rnd,'no-sample px',z.sum(),'|h|>0 %.1f%%'%((h!=0).mean()*100))
    Tf=full(T); Sg[cv2.dilate(z,K(3))>0]=Tf[cv2.dilate(z,K(3))>0]
print(C.round(2).tolist())
os.makedirs(S+'/rm',exist_ok=True); os.makedirs(S+'/mask',exist_ok=True)
for k,i in enumerate(P):
    Mi=cv2.invertAffineTransform(np.float32(reg[str(i)])); wp=lambda a,f=cv2.INTER_CUBIC,bm=cv2.BORDER_REPLICATE:cv2.warpAffine(a,Mi,(W,H),flags=f,borderMode=bm)
    tgt=wp(Sg+h[...,None]*C[k]+full(off[k])); t=wp(txt[k],cv2.INTER_NEAREST); b=raw[k].astype(np.float32)
    ob=np.zeros((H,W),np.uint8)
    for (a,c,e,f) in OBS[i]: ob[c:f,a:e]=1
    t[ob>0]=0; d=cv2.distanceTransform(1-t,cv2.DIST_L2,5); al=np.clip((46-d)/14,0,1)
    e=cv2.distanceTransform(1-ob,cv2.DIST_L2,5); ie=cv2.distanceTransform(wp(inner,cv2.INTER_NEAREST,cv2.BORDER_CONSTANT),cv2.DIST_L2,5)
    al=np.where(d>7,al*np.clip(e/6,0,1)*np.clip(ie/14,0,1),al); al[ob>0]=0; al[ie==0]=0
    q=(al==0)&(ie>0)&(ob==0); qq=al>.5; hp=(b-gb(b,1.5))[q]; s=1.4826*np.median(np.abs(hp)); hB=(tgt-gb(tgt,1.5))[qq]; sB=1.4826*np.median(np.abs(hB)); add=np.sqrt(max(s*s-sB*sB,0))
    rng=np.random.default_rng(i); g=gb(rng.normal(0,1,(H,W)).astype(np.float32),.8); g=g/(g-gb(g,1.5)).std()*add
    out=np.clip(b*(1-al[...,None])+(tgt+g[...,None])*al[...,None],0,255).round().astype(np.uint8)
    cv2.imwrite(f'{S}/rm/b{i}.png',out); cv2.imwrite(f'{S}/mask/a{i}.png',(al*255).astype(np.uint8)); cv2.imwrite(f'{S}/mask/t{i}.png',t*255)
    print(i,'area %.1f%%'%((al>0).mean()*100),'grain %.2f/%.2f'%(s,sB)); cv2.imwrite(f'{S}/v{i}.jpg',cv2.resize(out,None,fx=.6,fy=.6,interpolation=cv2.INTER_AREA))
