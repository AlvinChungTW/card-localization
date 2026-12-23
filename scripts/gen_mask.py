import sys, json
import numpy as np, cv2
from imgio import imread, imwrite   # 中文路徑也能讀寫
from strip_fill import strip_fill
# Generic text removal driven by a per-card zone list.
# zone kinds:  ink   = dark text on light textured paper -> inpaint (2 passes)
#              grad / rect = dark text on a bar / label / button (gradient, glare, texture)
#              white = light text on a dark bar
#   grad / rect / white 預設用 strip_fill.py：只補字母像素，保留底色的亮光、漸層、刷紋（2026-12-16 起）。
#   舊做法「整個文字矩形逐列內插」會抹平文字後面的亮光、在深色條兩端帶進灰色；真的需要時在 zone 加 "legacy": true。
# usage: gen_mask.py page.png x y w h zones.json out_prefix
p, x, y, w, h, zj, outp = sys.argv[1], *map(int, sys.argv[2:6]), sys.argv[6], sys.argv[7]
ZONES = json.load(open(zj))
im = imread(p)[:, :, :3]
C = im[y:y + h, x:x + w].copy(); H, W = C.shape[:2]

def small_comps(m, maxw=120, maxh=60, mina=5):
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    keep = np.zeros(n, bool)
    for i in range(1, n):
        keep[i] = st[i][2] <= maxw and st[i][3] <= maxh and st[i][4] >= mina and not (st[i][3] <= 4 and st[i][2] >= 40) and not (st[i][2] <= 4 and st[i][3] >= 40)
    return keep[lab]

def text_lines(m, minh=10):
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    cl = cv2.dilate(m.astype(np.uint8), np.ones((7, 31), np.uint8))
    nc, clab, cst, _ = cv2.connectedComponentsWithStats(cl, connectivity=8)
    members = np.zeros(nc, int); top = np.full(nc, 10 ** 6); bot = np.zeros(nc, int)
    for i in range(1, n):
        ys, xs = np.nonzero(lab == i); j = clab[ys[0], xs[0]]
        members[j] += 1; top[j] = min(top[j], st[i][1]); bot[j] = max(bot[j], st[i][1] + st[i][3])
    good = np.zeros(nc, bool)
    for j in range(1, nc):
        good[j] = members[j] >= 2 and cst[j][2] >= 25 and bot[j] - top[j] >= minh
    return m & good[clab], (cl > 0) & good[clab]

def fill_holes(mask):
    mu = mask.astype(np.uint8); ff = mu.copy(); fm = np.zeros((mu.shape[0] + 2, mu.shape[1] + 2), np.uint8)
    cv2.floodFill(ff, fm, (0, 0), 1)
    return (mu > 0) | (ff == 0)

def zmask(z):
    m = np.zeros((H, W), bool); m[z['y0']:z['y1'], z['x0']:z['x1']] = True
    for ex in z.get('exclude', []): m[ex[1]:ex[3], ex[0]:ex[2]] = False
    return m

def rowfill(img, M):
    out = img.astype(np.float32).copy(); sm = cv2.blur(out, (5, 1))
    for r in np.nonzero(M.any(axis=1))[0]:
        xs = np.nonzero(M[r])[0]
        for run in np.split(xs, np.nonzero(np.diff(xs) > 1)[0] + 1):
            a_, b_ = run[0], run[-1]
            lv = sm[r, max(a_ - 3, 0)]; rv = sm[r, min(b_ + 3, W - 1)]
            t = np.linspace(0, 1, b_ - a_ + 3)[1:-1][:, None]
            out[r, a_:b_ + 1] = lv * (1 - t) + rv * t
    return np.clip(out, 0, 255).round().astype(np.uint8)

out = C.copy(); allm = np.zeros((H, W), bool)
for z in ZONES:
    Z = zmask(z)
    g = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY).astype(np.int16)
    if z['kind'] in ('grad', 'rect', 'white') and not z.get('legacy'):
        pol = 'light' if z['kind'] == 'white' else 'dark'
        before = out.copy()
        out, md, _ = strip_fill(out, (z['x0'], z['y0'], z['x1'], z['y1']), pol, thr=z.get('thr', 28 if pol == 'dark' else 40))
        md &= Z
        out = np.where(md[..., None], out, before)                 # exclude 的矩形、範圍外都保持原樣
        allm |= md
        continue
    if z['kind'] in ('ink', 'grad'):
        win = z.get('win', 31)
        bg = cv2.medianBlur(g.astype(np.uint8), win).astype(np.int16)
        d = (bg - g > z.get('thr', 28)) & (bg > z.get('bmin', 130)) & Z
        m, lines = text_lines(small_comps(d, maxh=z.get('maxh', 60)), z.get('minh', 10))
        m = fill_holes(m)
        m |= (bg - g > 12) & lines & Z & (cv2.dilate(m.astype(np.uint8), np.ones((3, 7), np.uint8)) > 0)
        md = (cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & (cv2.dilate(Z.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
        if z['kind'] == 'ink':
            out = cv2.inpaint(out, md.astype(np.uint8), 6, cv2.INPAINT_TELEA)
            g2 = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY).astype(np.int16)
            bg2 = cv2.medianBlur(g2.astype(np.uint8), win).astype(np.int16)
            m2 = (bg2 - g2 > 12) & lines & Z
            md2 = cv2.dilate(m2.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
            if md2.any(): out = cv2.inpaint(out, md2.astype(np.uint8), 6, cv2.INPAINT_TELEA)
            md |= md2
        else:
            out = rowfill(out, md)
    else:  # 'white' (light text on dark bar) or 'rect' (dark text on textured bar): fill the text rectangle row-wise
        bg = cv2.medianBlur(g.astype(np.uint8), 41).astype(np.int16)
        d = ((g - bg > 40) if z['kind'] == 'white' else ((bg - g > z.get('thr', 28)) & (bg > z.get('bmin', 100)))) & Z
        m, lines = text_lines(small_comps(d, maxh=z.get('maxh', 50)), z.get('minh', 10))
        md = np.zeros((H, W), bool)
        if m.any():
            ys, xs = np.nonzero(m); P_ = z.get('pad', 6)
            md[max(ys.min() - P_, z['y0']):min(ys.max() + P_ + 1, z['y1']), max(xs.min() - P_, z['x0']):min(xs.max() + P_ + 1, z['x1'])] = True
            md &= Z
            out = rowfill(out, md)
    allm |= md
vis = C.copy(); vis[allm] = (0, 0, 255)
imwrite(outp + '_mask.png', vis); imwrite(outp + '_inp.png', out)
print(json.dumps({'mask_px': int(allm.sum())}))
