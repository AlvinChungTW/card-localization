# -*- coding: utf-8 -*-
"""
harmonic_fill.py — 平滑漸層色塊（藍／綠能力框、星雲）上的字：調和內插補底＋紙紋

為什麼：patchfill 的低頻是「乾淨像素的模糊平均」，字佔滿框、乾淨像素少時會出現一塊塊深淺不同的色斑，字行上緣留一排短線。
這裡改解拉普拉斯方程：清除範圍的顏色由四周乾淨底色平滑過渡，沒有色斑、沒有接縫；再疊上同區的紙紋（布紋、網紋）。

hfill(im, F, ex, zone, seed=0, cl=9) → 新圖（BGR uint8），只改 F
- F：要補的像素。整行字用水平閉運算（約 41px）連成一條，連同陰影一起補，比只補字母乾淨。
- ex：不能當底色的像素（圖示、圓鈕、框線、黑邊）：不參與計算，也不會把顏色滲進來。
- zone：(x0, y0, x1, y1) 計算範圍，要包住 F 並留 20px 以上乾淨底色。
- cl：紙紋殘差上限；平滑色塊 9，星雲這類有顆粒的底 16。殘差大於 1.8*cl 的像素（星點、邊緣）不當紙紋來源。
只用 numpy、cv2（由粗到細迭代），一個文字框約 1 秒。（2026-12-27 Space Base 卡牌）
"""
import numpy as np, cv2
from patchfill import _clean_spots, _tile


def relax(V,f,ok,it):
    use=(f|ok).astype(np.float32); pad=lambda a:np.pad(a,((1,1),(1,1))+((0,0),)*(a.ndim-2))
    U=pad(use); D=U[2:,1:-1]+U[:-2,1:-1]+U[1:-1,2:]+U[1:-1,:-2]; D=np.maximum(D,1e-6)[...,None]; V=V*use[...,None]
    for _ in range(it):
        Q=pad(V); V=np.where(f[...,None],(Q[2:,1:-1]+Q[:-2,1:-1]+Q[1:-1,2:]+Q[1:-1,:-2])/D,V)
    return V
def solve(V,f,ok):
    h,w=f.shape
    if min(h,w)>24:   # 先在半尺寸解，當作初值
        h2,w2=(h+1)//2,(w+1)//2; o=cv2.resize(ok.astype(np.float32),(w2,h2),interpolation=cv2.INTER_AREA); g=cv2.resize(f.astype(np.float32),(w2,h2),interpolation=cv2.INTER_AREA)
        a=cv2.resize(V*ok[...,None],(w2,h2),interpolation=cv2.INTER_AREA)/np.maximum(o,1e-3)[...,None]; f2=(g>0)&(o<.6); o2=(o>.3)&~f2
        c=cv2.resize(solve(a,f2,o2),(w,h),interpolation=cv2.INTER_LINEAR); V=np.where(f[...,None],c,V)
    else: V=np.where(f[...,None],V[ok].mean(0),V)
    return relax(V.astype(np.float32),f,ok,150)
def hfill(im, F, ex, zone, seed=0, cl=9):
    """調和內插：F 用周圍乾淨底色解拉普拉斯方程（ex＝圖示、框線、黑邊：不參與，視為無流量邊界），再疊上同區的紙紋殘差"""
    x0,y0,x1,y1=zone; f=F[y0:y1,x0:x1]; e=ex[y0:y1,x0:x1]&~f; sub=im[y0:y1,x0:x1].astype(np.float32); ok=~(f|e)
    m=ok.astype(np.float32); s=5; LFk=cv2.GaussianBlur(sub*m[...,None],(0,0),s)/np.maximum(cv2.GaussianBlur(m,(0,0),s),1e-3)[...,None]
    L=np.where(f[...,None],solve(LFk,f,ok),LFk)
    R=np.where(ok[...,None],sub-LFk,0); clean=np.zeros((0,2),int); bad=cv2.dilate((~ok).astype(np.uint8),np.ones((3,3)))>0
    bad|=cv2.dilate((np.abs(R).max(axis=2)>cl*1.8).astype(np.uint8),np.ones((3,3)))>0   # 殘差大的像素（邊緣、星點）不當紙紋來源
    for P in (18,12,8):
        clean=_clean_spots(bad,P)
        if len(clean)>20: break
    res=_tile(f.shape,f,R,clean,P,max(3,min(10,P//2+1)),np.random.default_rng(seed),near_rows=None) if len(clean) else np.zeros_like(sub)
    out=im.copy(); o=out[y0:y1,x0:x1]; o[f]=np.clip(L+np.clip(res,-cl,cl),0,255)[f].round().astype(np.uint8); return out
