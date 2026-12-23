# -*- coding: utf-8 -*-
# 【參考程式】大張金屬圖板整套去英文（黑色標籤白字→文字矩形逐列內插；金屬船名列→紋理補丁；
# 白紙文字框→白紙平滑填補（boxfill 在字行撐滿框寬時會抄到框線的灰）；框內灰色膠囊標題→膠囊內逐列內插）。
# 範例來源：某款桌遊的大張船艦圖板，區域座標是那個版型的，用在新版型時要改。
#
# 大張金屬圖板（例：船艦圖板）去英文
# usage: ship_mask.py page.png x y w h out_prefix
# 區域（船艦板座標，全部自動偵測文字範圍）：
#   tabs：上下兩排黑色標籤（白字）→ 文字矩形逐列內插（黑底漸層）
#   name：灰色金屬船名列（深色字）→ 紋理補丁（逐列明暗內插＋同列高頻紋理）
#   box ：左下白色文字框（深灰字）→ boxfill；框內灰色膠囊標題（白字）→ 膠囊內逐列內插
import sys, json, os
import numpy as np, cv2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scripts'))   # SKILL 的 scripts/（boxfill）
from boxfill import boxfill, spots
from imgio import imread, imwrite   # 中文路徑也能讀寫

p, x, y, w, h, outp = sys.argv[1], *map(int, sys.argv[2:6]), sys.argv[6]
im = imread(p)[:, :, :3]
C = im[y:y + h, x:x + w].copy()
G = cv2.cvtColor(C, cv2.COLOR_BGR2GRAY).astype(np.int16)
out = C.copy()
allm = np.zeros(G.shape, bool)
info = {}


def rectfill(img, bx0, by0, bx1, by1, seg=16, valid=None):
    """逐列：取矩形左右各 seg px（valid 內）的中位色，線性內插。"""
    o = img.astype(np.float32).copy()
    t = np.linspace(0, 1, bx1 - bx0 + 3)[1:-1][:, None]
    for r in range(by0, by1 + 1):
        L = o[r, max(bx0 - seg, 0):bx0 - 1]; R = o[r, bx1 + 2:bx1 + seg + 1]
        if valid is not None:
            vl = valid[r, max(bx0 - seg, 0):bx0 - 1]; vr = valid[r, bx1 + 2:bx1 + seg + 1]
            L = L[vl] if vl.sum() >= 3 else L; R = R[vr] if vr.sum() >= 3 else R
        lv = np.median(L, axis=0); rv = np.median(R, axis=0)
        o[r, bx0:bx1 + 1] = lv * (1 - t) + rv * t
    return np.clip(o, 0, 255).round().astype(np.uint8)


def clusters(m, kx=25, ky=9, mina=30):
    """把字的像素聚成字串（橫向膨脹），回傳每串的外框。"""
    d = cv2.dilate(m.astype(np.uint8), np.ones((ky, kx), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(d)
    res = []
    for i in range(1, n):
        bx, by, bw, bh, a = st[i]
        mm = m & (lab == i)
        if mm.sum() < mina: continue
        ys, xs = np.nonzero(mm)
        res.append((xs.min(), ys.min(), xs.max(), ys.max()))
    return res


# ---- tabs ------------------------------------------------------------------
tabs = []
for (ty0, ty1) in [(5, 125), (1065, min(h, 1215))]:
    band = np.zeros(G.shape, bool); band[ty0:ty1, 110:w - 90] = True
    dark = (G < 75) & band
    bar = cv2.morphologyEx(dark.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((31, 41), np.uint8)) > 0
    inner = cv2.erode(bar.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    txt = inner & (G > 95)
    nt_, lt_, stt, _ = cv2.connectedComponentsWithStats(txt.astype(np.uint8))
    kk = np.zeros(nt_, bool)
    for q in range(1, nt_):
        qx, qy, qw, qh, qa = stt[q]
        if not (6 <= qh <= 45 and qw <= 70 and qa >= 8): continue
        comp = lt_[qy:qy + qh, qx:qx + qw] == q
        if G[qy:qy + qh, qx:qx + qw][comp].max() < 170: continue          # 灰色分隔條、框邊不是字
        y0_, y1_, x0_, x1_ = max(qy - 6, 0), qy + qh + 6, max(qx - 6, 0), qx + qw + 6
        ring = ~(cv2.dilate((lt_[y0_:y1_, x0_:x1_] > 0).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
        if (G[y0_:y1_, x0_:x1_][ring] < 75).mean() < 0.75: continue        # 字的四周要是黑底
        kk[q] = True
    txt = kk[lt_]
    for (cx0, cy0, cx1, cy1) in clusters(txt, kx=61, ky=11, mina=60):
        if cy1 - cy0 > 60 or cy1 - cy0 < 18 or cy0 < 4 or cy1 > h - 6 or cx1 - cx0 < 40:
            info.setdefault('skipped', []).append([int(cx0), int(cy0), int(cx1), int(cy1)]); continue
        bx0, bx1, by0, by1 = cx0 - 4, cx1 + 4, cy0 - 3, cy1 + 3
        out = rectfill(out, bx0, by0, bx1, by1, seg=14, valid=dark & ~txt)
        allm[by0:by1 + 1, bx0:bx1 + 1] = True
        tabs.append([int(bx0), int(by0), int(bx1), int(by1)])
info['tabs'] = tabs

# ---- name bar ---------------------------------------------------------------
NY0, NY1, NX0, NX1 = 930, 1060, 690, 2240
Z = np.zeros(G.shape, bool); Z[NY0:NY1, NX0:NX1] = True
bg = cv2.medianBlur(G.astype(np.uint8), 41).astype(np.int16)
nt = Z & (bg - G > 45) & (bg > 140)
n, lab, st, _ = cv2.connectedComponentsWithStats(nt.astype(np.uint8))
keep = np.zeros(n, bool)
for i in range(1, n):
    keep[i] = 6 <= st[i][3] <= 60 and st[i][2] <= 80 and st[i][4] >= 15 and 945 <= st[i][1] and st[i][1] + st[i][3] <= 1032
nt = keep[lab]
cl = [c for c in clusters(nt, kx=41, ky=9, mina=200)]
if cl:
    x0 = min(c[0] for c in cl) - 10; x1 = max(c[2] for c in cl) + 10
    y0 = min(c[1] for c in cl) - 7; y1 = max(c[3] for c in cl) + 7
    E, SIG = 6, 10
    X0, Y0, X1, Y1 = x0 - E, y0 - E, x1 + E, y1 + E
    f = out.astype(np.float32)
    Lp = np.median(f[Y0:Y1, X0 - 14:X0 - 2], axis=1); Rp = np.median(f[Y0:Y1, X1 + 2:X1 + 14], axis=1)
    Lp = cv2.GaussianBlur(Lp[:, None, :], (1, 5), 0)[:, 0, :]; Rp = cv2.GaussianBlur(Rp[:, None, :], (1, 5), 0)[:, 0, :]
    W_ = X1 - X0; H_ = Y1 - Y0
    t = np.linspace(0, 1, W_)[None, :, None]
    base = Lp[:, None, :] * (1 - t) + Rp[:, None, :] * t
    # 紋理來源：同列、文字左邊（或右邊）沒有字的一段
    hpall = f[Y0:Y1] - cv2.GaussianBlur(f[Y0:Y1], (0, 0), SIG)
    best = None
    for sx0 in range(NX0 - 60, NX1 + 60 - 200, 10):
        sx1 = sx0 + 200
        if sx1 > X0 - 15 and sx0 < X1 + 15: continue
        e = hpall[:, sx0:sx1].std()
        if best is None or e < best[0]: best = (e, sx0, sx1)
    sx0, sx1 = best[1], best[2]
    hp = hpall[:, sx0:sx1]
    sd = np.median(np.abs(hp)) * 1.4826 + 1e-3
    hp = np.clip(hp, -2.5 * sd, 2.5 * sd)
    info['name_src'] = [int(sx0), int(sx1)]
    tiles, k = [], 0
    while sum(a.shape[1] for a in tiles) < W_:
        tiles.append(hp if k % 2 == 0 else hp[:, ::-1]); k += 1
    tex = np.concatenate(tiles, axis=1)[:, :W_]
    patch = np.clip(base + tex, 0, 255)
    ay = np.minimum(np.arange(H_) + 1, H_ - np.arange(H_)) / float(E + 1)
    ax = np.minimum(np.arange(W_) + 1, W_ - np.arange(W_)) / float(E + 1)
    a = np.clip(np.minimum(ay[:, None], ax[None, :]), 0, 1)[:, :, None]
    f[Y0:Y1, X0:X1] = a * patch + (1 - a) * f[Y0:Y1, X0:X1]
    out = np.clip(f, 0, 255).round().astype(np.uint8)
    allm[Y0:Y1, X0:X1] = True
    info['name'] = [int(x0), int(y0), int(x1), int(y1)]

# ---- text box -----------------------------------------------------------------
BX0, BY0, BX1, BY1 = 130, 660, 690, 1045
Zb = np.zeros(G.shape, bool); Zb[BY0:BY1, BX0:BX1] = True
white = (G > 200) & Zb
wcl = cv2.morphologyEx(white.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
n, lab, st, _ = cv2.connectedComponentsWithStats(wcl)
i = 1 + int(np.argmax(st[1:, 4]))
px, py, pw, ph = st[i][:4]
panel = lab == i
panel_f = cv2.morphologyEx(panel.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((61, 61), np.uint8)) > 0
inner = cv2.erode(panel_f.astype(np.uint8), np.ones((11, 11), np.uint8)) > 0
info['panel'] = [int(px), int(py), int(pw), int(ph)]
# 膠囊標題：面板內的中灰大塊
zin = np.zeros(G.shape, bool); zin[py + 15:py + ph - 15, px + 40:px + pw - 20] = True
pill = zin & (G > 60) & (G < 150)
pill = cv2.morphologyEx(pill.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
n2, lab2, st2, _ = cv2.connectedComponentsWithStats(pill)
pills = []
for j in range(1, n2):
    qx, qy, qw, qh, qa = st2[j]
    if qw >= 150 and qh >= 45 and qa > 0.6 * qw * qh:
        P = lab2 == j
        Pf = cv2.morphologyEx(P.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((41, 41), np.uint8)) > 0
        Pin = cv2.erode(Pf.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
        txt = Pin & (G > 150)
        if txt.sum() > 30:
            ys, xs = np.nonzero(txt)
            bx0, bx1, by0, by1 = xs.min() - 4, xs.max() + 4, ys.min() - 3, ys.max() + 3
            out = rectfill(out, bx0, by0, bx1, by1, seg=12, valid=Pf & ~txt)
            allm[by0:by1 + 1, bx0:bx1 + 1] = True
        pills.append([int(qx), int(qy), int(qw), int(qh)])
        inner &= ~cv2.dilate(Pf.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
info['pills'] = pills
# 白底上的深灰字
gb = cv2.medianBlur(G.astype(np.uint8), 31).astype(np.int16)
dt = inner & (gb - G > 28) & (gb > 200)
n3, lab3, st3, _ = cv2.connectedComponentsWithStats(dt.astype(np.uint8))
k3 = np.zeros(n3, bool)
for j in range(1, n3):
    k3[j] = st3[j][3] <= 45 and st3[j][2] <= 90 and st3[j][4] >= 4
dt = k3[lab3]
# 和外框相連的非白色塊（框線轉角）不是字
nonw = (G <= 200) & Zb
nn, ln, sn, _ = cv2.connectedComponentsWithStats(nonw.astype(np.uint8), connectivity=8)
frame = np.zeros(nn, bool)
for j in range(1, nn):
    frame[j] = sn[j][4] > 4000
dt &= ~frame[ln]
# 只留成行的字（同一行至少 3 個字塊、寬 ≥ 40），排除框線轉角
lines = cv2.dilate(dt.astype(np.uint8), np.ones((9, 31), np.uint8))
nl, ll, sl, _ = cv2.connectedComponentsWithStats(lines)
goodl = np.zeros(nl, bool)
for j in range(1, nl):
    goodl[j] = sl[j][2] >= 40 and len(np.unique(lab3[(ll == j) & dt])) >= 3
dt &= goodl[ll]
near = cv2.dilate(dt.astype(np.uint8), np.ones((13, 13), np.uint8)) > 0
md = (cv2.dilate(dt.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0) | (near & (gb - G > 8))
md = cv2.dilate(md.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
md &= inner
md[945:1010, 580:650] = False   # 文字框右下角的框線凹口（每張船艦板同位置）
md[650:735, 130:230] = False    # 左上角凹口
if md.any():
    f = out.astype(np.float32)
    Wt = ((G > 200) & ~md & Zb).astype(np.float32)
    est = np.zeros_like(f); have = np.zeros(G.shape, bool)
    for sg in (6, 14, 30, 60):
        num = cv2.GaussianBlur(f * Wt[..., None], (0, 0), sg); den = cv2.GaussianBlur(Wt, (0, 0), sg)[..., None]
        e = num / np.maximum(den, 1e-6); ok = (den[..., 0] > 0.05) & ~have
        est[ok] = e[ok]; have |= ok
    # 紙面細微雜訊：從同框乾淨白紙取殘差，避免補出來的區域過於平滑
    rng = np.random.default_rng(int(x) * 7 + int(y))
    res = (f - est)[(Wt > 0) & inner]
    if len(res) > 100:
        noise = res[rng.integers(0, len(res), md.sum())]
        noise = np.clip(noise, -6, 6)
    else:
        noise = 0
    f[md] = est[md] + noise
    out = np.clip(f, 0, 255).round().astype(np.uint8)
allm |= md
info['box_px'] = int(md.sum())

vis = C.copy(); vis[allm] = (vis[allm] * 0.4 + np.array([0, 0, 255]) * 0.6).astype(np.uint8)
imwrite(outp + '_mask.png', vis); imwrite(outp + '_inp.png', out)
print(json.dumps(info))
