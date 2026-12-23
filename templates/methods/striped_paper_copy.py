# -*- coding: utf-8 -*-
# 【參考程式】同框紙紋複製（去英文方法：有規則細橫紋的紙面，修補 inpaint 會把紋路抹糊）。
# 逐行從同框空白紙面整條複製，比對上下 5 列紋路相位，再用排除文字的低頻光影修正明暗；空白紙不夠就向同頁字最少的卡借紙面。
# 範例來源：角色卡（文字框、名稱標籤），區域座標是那個版型的，用在新版型時要改。
#
import sys, os, json
import numpy as np, cv2
import sys as _sys, os as _os; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..', 'scripts'))
from imgio import imread, imwrite   # 中文路徑也能讀寫
# Text removal for character cards.
#  - text box (striped paper): each text-line band is replaced by a clean block of paper copied from
#    the same columns higher/lower in the box, choosing the vertical offset whose rows just above and
#    below match best (keeps the stripe phase), with a per-column brightness correction and a soft edge.
#  - name tab / skill buttons (smooth vertical gradient): row-wise linear interpolation.
# usage: char_mask.py page.png x y w h out_prefix
p, x, y, w, h, outp = sys.argv[1], *map(int, sys.argv[2:6]), sys.argv[6]
im = imread(p)[:, :, :3]
C = im[y:y+h, x:x+w].copy()
H, W = C.shape[:2]
g = cv2.cvtColor(C, cv2.COLOR_BGR2GRAY).astype(np.int16)
TEXT = (28, 515, W - 28, 958)
ZONES = {
    'name':   (22, 22, 410, 92, 61, 14, True),
    'text':   TEXT + (31, 10, False),
    'skills': (22, 965, W - 22, 1035, 45, 10, True),
}
MAXH = {'name': 45, 'text': 40, 'skills': 24
}

def small_comps(m, maxw=120, maxh=60, mina=4, thinw=15):
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    keep = np.zeros(n, bool)
    for i in range(1, n):
        keep[i] = st[i][2] <= maxw and st[i][3] <= maxh and st[i][4] >= mina and not (st[i][3] <= 4 and st[i][2] >= thinw)
    return keep[lab]

def text_lines(m, min_h):
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    cl = cv2.dilate(m.astype(np.uint8), np.ones((7, 31), np.uint8))
    nc, clab, cst, _ = cv2.connectedComponentsWithStats(cl, connectivity=8)
    members = np.zeros(nc, int); top = np.full(nc, 10 ** 6); bot = np.zeros(nc, int)
    for i in range(1, n):
        ys, xs = np.nonzero(lab == i); j = clab[ys[0], xs[0]]
        members[j] += 1; top[j] = min(top[j], st[i][1]); bot[j] = max(bot[j], st[i][1] + st[i][3])
    good = np.zeros(nc, bool)
    for j in range(1, nc):
        good[j] = members[j] >= 2 and cst[j][2] >= 25 and bot[j] - top[j] >= min_h
    return m & good[clab]

def fill_holes(mask):
    mu = mask.astype(np.uint8); ff = mu.copy(); fm = np.zeros((mu.shape[0] + 2, mu.shape[1] + 2), np.uint8)
    cv2.floodFill(ff, fm, (0, 0), 1)
    return (mu > 0) | (ff == 0)

def light_panels(zone, kernel):
    """bright bevelled faces. Skill buttons: vertical-only closing (does not bridge the gaps between buttons).
    Name tab: square closing (capitals touch the dark top bevel, so there is no bright pixel above them)."""
    x0, y0, x1, y1 = zone[:4]
    b = np.zeros((H, W), np.uint8); b[y0:y1, x0:x1] = (g[y0:y1, x0:x1] > 150)
    b = cv2.morphologyEx(b, cv2.MORPH_CLOSE, kernel)
    n, lab, st, _ = cv2.connectedComponentsWithStats(b)
    out = np.zeros((H, W), bool)
    for i in range(1, n):
        if st[i][4] > 3000 and st[i][2] >= 80:
            out |= fill_holes(lab == i)
    return cv2.erode(out.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0

masks = {}
for zn, z in ZONES.items():
    x0, y0, x1, y1, win, minh, panel = z
    bg = cv2.medianBlur(g.astype(np.uint8), win).astype(np.int16)
    d = (bg - g > 30) & (bg > 140)
    Z = np.zeros((H, W), bool); Z[y0:y1, x0:x1] = True
    if zn == 'text':
        Z[880:, :60] = False; Z[880:, W - 60:] = False          # corner screws
    core = None
    if panel:
        P = light_panels(z, np.ones((31, 31), np.uint8) if zn == 'name' else np.ones((41, 1), np.uint8))
        Z &= P
        core = cv2.erode(P.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    dz = (d & Z).astype(np.uint8)
    hline = cv2.morphologyEx(dz, cv2.MORPH_OPEN, np.ones((1, 41), np.uint8))      # long horizontal rules / bevels
    hline = cv2.dilate(hline, np.ones((3, 1), np.uint8))
    if zn == 'name':
        Zfull = np.zeros((H, W), bool); Zfull[y0:y1, x0:x1] = True
        dz = (d & Zfull).astype(np.uint8)
        hline = cv2.dilate(cv2.morphologyEx(dz, cv2.MORPH_OPEN, np.ones((1, 41), np.uint8)), np.ones((3, 1), np.uint8))
    sc = small_comps((dz > 0) & (hline == 0), maxh=MAXH[zn], thinw=60 if zn == 'text' else 15)
    if core is not None:                                  # on tabs/buttons: stroke centre must be well inside the face
        n_, lab_, st_, cen_ = cv2.connectedComponentsWithStats(sc.astype(np.uint8), connectivity=8)
        keep_ = np.zeros(n_, bool)
        for i in range(1, n_):
            cx_, cy_ = int(round(cen_[i][0])), int(round(cen_[i][1]))
            keep_[i] = core[cy_, cx_]
        sc = keep_[lab_]
    m = fill_holes(text_lines(sc, minh))
    band = cv2.dilate(m.astype(np.uint8), np.ones((3, 7), np.uint8)) > 0
    m |= (bg - g > 12) & band & Z
    masks[zn] = (cv2.dilate(m.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0) & ((cv2.dilate(Z.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0) if zn == 'skills' else True)
    if zn == 'text':
        RAW = m.copy()

out = C.astype(np.float32).copy()

# ---- panels: row-wise interpolation -------------------------------------------------------------
sm = cv2.blur(C.astype(np.float32), (5, 1))
for zn in ('name', 'skills'):
    M = masks[zn]
    for r in np.nonzero(M.any(axis=1))[0]:
        xs = np.nonzero(M[r])[0]
        for run in np.split(xs, np.nonzero(np.diff(xs) > 1)[0] + 1):
            a, b = run[0], run[-1]
            lv = sm[r, max(a - 3, 0)]; rv = sm[r, min(b + 3, W - 1)]
            t = np.linspace(0, 1, b - a + 3)[1:-1][:, None]
            out[r, a:b + 1] = lv * (1 - t) + rv * t

# ---- text box: phase-matched block copy, one text line at a time ---------------------------------
M0 = masks['text']
tx0, ty0, tx1, ty1 = TEXT
Cf = C.astype(np.float32)
# forbidden source rows: horizontal divider lines (mostly dark across the box)
dark_frac = (g[:, tx0 + 20:tx1 - 20] < 110).mean(axis=1)
forbid = np.zeros(H, bool); forbid[dark_frac > 0.4] = True
forbid = cv2.dilate(forbid.astype(np.uint8)[:, None], np.ones((21, 1), np.uint8))[:, 0] > 0
# text lines from the raw mask: split at valleys of the row coverage profile
prof = RAW[:, tx0:tx1].sum(axis=1).astype(np.float32)
sp = np.convolve(prof, np.ones(5) / 5, 'same')
rows_on = np.nonzero(prof > 0)[0]
lines = []
if len(rows_on):
    groups = np.split(rows_on, np.nonzero(np.diff(rows_on) > 2)[0] + 1)
    for gr in groups:
        a0, a1 = gr[0], gr[-1]
        cuts = [a0]
        r = a0 + 18
        while r < a1 - 12:
            win = sp[r:r + 20]
            k = r + int(np.argmin(win))
            if sp[k] < 0.35 * sp[a0:a1 + 1].max():
                cuts.append(k); r = k + 18
            else:
                r += 4
        cuts.append(a1 + 1)
        for i in range(len(cuts) - 1):
            lines.append([cuts[i], cuts[i + 1] - 1])
bands = []
for i, (l0, l1) in enumerate(lines):
    a0 = l0 - 4; a1 = l1 + 4
    if i > 0: a0 = max(a0, (lines[i - 1][1] + l0) // 2 + 1)
    if i + 1 < len(lines): a1 = min(a1, (l1 + lines[i + 1][0]) // 2)
    bands.append((a0, a1))
K = 5
# low-frequency paper shading with the text excluded (normalised convolution) - no chaining between lines
valid = (~M0).astype(np.float32)
valid[:ty0] = 0; valid[ty1:] = 0; valid[:, :tx0] = 0; valid[:, tx1:] = 0
valid[forbid] = 0
num = cv2.GaussianBlur(Cf * valid[..., None], (0, 0), 18)
den = cv2.GaussianBlur(valid, (0, 0), 18)[..., None]
LF = num / np.maximum(den, 1e-3)
# optional donor: an already-cleaned card of the same template (argv[7]) used when this card has no clean paper
DON = None
if len(sys.argv) > 7:
    d_ = imread(sys.argv[7])[:, :, :3].astype(np.float32)
    # align donor to this card: dx from the text box's left/right frame edges, dy from the box's top edge
    dgf = cv2.cvtColor(np.clip(d_, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
    tgf = g.astype(np.float32)
    def shift(pa, pb, R=12):
        best_ = None
        for k in range(-R, R + 1):
            a_ = pa[R:len(pa) - R]; b_ = pb[R + k:len(pb) - R + k]
            n_ = min(len(a_), len(b_)); c_ = np.corrcoef(a_[:n_], b_[:n_])[0, 1]
            if best_ is None or c_ > best_[0]: best_ = (c_, k)
        return best_[1]
    colp = lambda im_: np.abs(cv2.Sobel(im_[600:900], cv2.CV_32F, 1, 0)).sum(axis=0)
    rowp = lambda im_: np.abs(cv2.Sobel(im_[470:560, 150:520], cv2.CV_32F, 0, 1)).sum(axis=1)
    wmin = min(W, dgf.shape[1])
    ddx = shift(colp(tgf)[:wmin], colp(dgf)[:wmin])
    ddy = shift(rowp(tgf), rowp(dgf))
    Mt = np.float32([[1, 0, -ddx], [0, 1, -ddy]])
    DON = cv2.warpAffine(d_, Mt, (W, H), borderMode=cv2.BORDER_REPLICATE)
    print('donor offset', ddx, ddy)
    dg = cv2.cvtColor(np.clip(DON, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY)
    dfrac = (dg[:, tx0 + 20:tx1 - 20] < 110).mean(axis=1)
    dforbid = cv2.dilate((dfrac > 0.4).astype(np.uint8)[:, None], np.ones((21, 1), np.uint8))[:, 0] > 0
    dvalid = np.zeros((H, W), np.float32); dvalid[ty0:ty1, tx0:tx1] = 1; dvalid[dforbid] = 0
    DLF = cv2.GaussianBlur(DON * dvalid[..., None], (0, 0), 18) / np.maximum(cv2.GaussianBlur(dvalid, (0, 0), 18)[..., None], 1e-3)

def find_source(r0, r1, c0, c1, donor=False):
    SRC = DON if donor else Cf
    hgt = r1 - r0 + 1
    top = out[r0 - K:r0, c0:c1]
    use_bot = not M0[r1 + 1:r1 + 1 + K, c0:c1].any() and not forbid[r1 + 1:r1 + 1 + K].any()
    bot = out[r1 + 1:r1 + 1 + K, c0:c1]
    best = None
    SRC_BOTTOM = 880                                   # below this the box has rounded corners and screws
    for s0 in range(ty0 + K, SRC_BOTTOM - hgt - K):
        if donor:
            if dforbid[s0 - K:s0 + hgt + K].any(): continue
        else:
            if abs(s0 - r0) < hgt + K: continue
            if forbid[s0 - K:s0 + hgt + K].any(): continue
            if M0[s0 - K:s0 + hgt + K, c0:c1].any(): continue
        st_ = SRC[s0 - K:s0, c0:c1]
        e = np.mean(((top - top.mean(0)) - (st_ - st_.mean(0))) ** 2)
        if use_bot:
            sb = SRC[s0 + hgt:s0 + hgt + K, c0:c1]
            e += np.mean(((bot - bot.mean(0)) - (sb - sb.mean(0))) ** 2)
        e += 0.002 * abs(s0 - r0)
        if best is None or e < best[0]: best = (e, s0)
    return None if best is None else best[1]

def paste(r0, r1, c0, c1, s0, seg, xfeather=None, donor=False):
    global out
    SRC, SLF = (DON, DLF) if donor else (Cf, LF)
    hgt = r1 - r0 + 1
    blk = SRC[s0:s0 + hgt, c0:c1].copy()
    blk += LF[r0:r1 + 1, c0:c1] - SLF[s0:s0 + hgt, c0:c1]
    al = cv2.GaussianBlur(cv2.dilate(seg[:, c0:c1].astype(np.uint8), np.ones((3, 9), np.uint8)).astype(np.float32), (0, 0), 2)
    al = np.clip(al * 1.5, 0, 1)
    if xfeather is not None:
        al = al * xfeather[None, :]
    al = al[..., None]
    out[r0:r1 + 1, c0:c1] = al * blk + (1 - al) * out[r0:r1 + 1, c0:c1]

used = {'self': 0, 'donor': 0, 'inpaint': 0}
for r0, r1 in bands:
    seg = M0[r0:r1 + 1]
    if not seg.any(): continue
    cols = np.nonzero(seg.any(axis=0))[0]
    c0, c1 = max(cols.min() - 6, tx0), min(cols.max() + 7, tx1)
    s0 = find_source(r0, r1, c0, c1)
    if s0 is not None:
        paste(r0, r1, c0, c1, s0, M0[r0:r1 + 1]); used['self'] += 1; continue
    if DON is not None:
        s0 = find_source(r0, r1, c0, c1, donor=True)
        if s0 is not None:
            paste(r0, r1, c0, c1, s0, M0[r0:r1 + 1], donor=True); used['donor'] += 1; continue
    used['inpaint'] += 1
    sub = np.zeros((H, W), np.uint8); sub[r0:r1 + 1, c0:c1] = M0[r0:r1 + 1, c0:c1]
    out = cv2.inpaint(np.clip(out, 0, 255).astype(np.uint8), sub, 5, cv2.INPAINT_TELEA).astype(np.float32)

outi = np.clip(out, 0, 255).round().astype(np.uint8)
allm = masks['name'] | masks['text'] | masks['skills']
vis = C.copy(); vis[allm] = (0, 0, 255)
imwrite(outp + '_mask.png', vis); imwrite(outp + '_inp.png', outi)
print(json.dumps({k: int(v.sum()) for k, v in masks.items()} | {'lines': len(bands)} | used))
