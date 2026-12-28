# usage: py verify_gimp.py <書代號>:<頁> …；GIMP 匯出 vs 底圖、預覽
import sys,json,os,numpy as np,cv2
from multiprocessing import Pool
cv2.setNumThreads(1)
def f(q):
    b,p=q; L=cv2.imread; D=lambda a,c:cv2.absdiff(a,c).max(2)
    B=L(f'{b}/base/page_{p}.png'); d=D(L(f'{b}/basechk/{p}.png'),B).max(); O=L(f'{b}/out/p{p:02d}.png')
    if not os.path.exists(f'{b}/plan_{p}.json'): return b,p,'底圖差',int(d),'成品差',int(D(O,B).max())
    V=L(f'chk/{b}_{p}.png'); do=D(O,B); mo=(do>40).astype(np.uint8); mv=(D(V,B)>40).astype(np.uint8); k=np.ones((13,13),np.uint8)
    a=(mo>0)&(cv2.dilate(mv,k)==0); c=(mv>0)&(cv2.dilate(mo,k)==0); r=np.argwhere(a|c); M=np.zeros(B.shape[:2],bool)
    for v in json.load(open(f'{b}/plan_{p}.json',encoding='utf-8')).values():
        for it in v['items']:
            s=max([x.get('size',0) for x in it['segs']]+[x.get('h',0) for x in it['segs']]); x0=int(it.get('x0',0)); M[max(0,int(it['cy']-s)):int(it['cy']+s),max(0,x0-30):]=True
    return b,p,'底圖差',int(d),'文字列外改動',int(((do>0)&~M).sum()),'GIMP多',int(a.sum()),'GIMP少',int(c.sum()),'墨量比',round(float(mo.sum()/mv.sum()),3),r.min(0).tolist()+r.max(0).tolist() if len(r) else ''
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8'); A=[(x.split(':')[0],int(x.split(':')[1])) for x in sys.argv[1:]]
    with Pool(4) as P:
        for r in P.imap(f,A): print(*r,flush=True)
