import sys, os, json
import numpy as np, cv2
sys.path.insert(0, os.path.dirname(__file__))
from skew import boundary_angle
from imgio import imread, imwrite   # 中文路徑也能讀寫
# find cards (splitting cards that touch), angle from each card's OWN silhouette
# usage: find_cards2.py pages_dir out.json
src, outp = sys.argv[1:3]
res = []
for f in sorted(x for x in os.listdir(src) if x.startswith('page_')):
    p = f[5:-4]
    im = imread(os.path.join(src, f))[:, :, :3]
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    mask = (g < 225).astype(np.uint8)
    B = 20; mask[:B] = 0; mask[-B:] = 0; mask[:, :B] = 0; mask[:, -B:] = 0
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask)
    def fill_holes(m):
        # near-white areas inside a card (text boxes, bright art at the edge) are not < 225 -> holes or bites.
        # Cards are convex (rounded rectangles): use the convex hull of the silhouette.
        cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        hull = cv2.convexHull(np.vstack(cs))
        out = np.zeros(m.shape, np.uint8); cv2.fillPoly(out, [hull], 1)
        return out > 0
    comps = [fill_holes(lab == k) for k in range(1, n) if st[k][4] > 300000]
    heights = sorted(int(np.ptp(np.nonzero(c.any(axis=1))[0])) for c in comps)
    typical = heights[len(heights) // 2]
    cards = []
    for c in comps:
        rows = np.nonzero(c.any(axis=1))[0]; y0, y1 = rows.min(), rows.max()
        if y1 - y0 > 1.6 * typical:                     # two touching cards: cut at the narrowest row
            rs = c.sum(axis=1)
            a, b = int(y0 + 0.35 * (y1 - y0)), int(y0 + 0.65 * (y1 - y0))
            cut = a + int(np.argmin(rs[a:b]))
            top = c.copy(); top[cut:] = False; bot = c.copy(); bot[:cut] = False
            cards += [fill_holes(top), fill_holes(bot)]
        else:
            cards.append(c)
    for c in cards:
        ys, xs = np.nonzero(c)
        x, y, w, h = int(xs.min()), int(ys.min()), int(np.ptp(xs) + 1), int(np.ptp(ys) + 1)
        own = np.where(cv2.dilate(c.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0, g, 255).astype(np.uint8)
        sub = own[max(y - 15, 0):y + h + 15, max(x - 15, 0):x + w + 15]
        ang = boundary_angle(sub)
        # save this card's own silhouette (dilated 4 px) as an RGBA mask for GIMP "alpha to selection"
        md = cv2.dilate(c.astype(np.uint8), np.ones((9, 9), np.uint8))
        k = sum(1 for r in res if r['page'] == p)
        mfile = os.path.join(os.path.dirname(outp), f'mask_p{p}_{k}.png')
        rgba = np.zeros(md.shape + (4,), np.uint8); rgba[..., :3] = 255; rgba[..., 3] = md * 255
        imwrite(mfile, rgba)
        res.append(dict(page=p, idx=k, bbox=[x, y, w, h], angle=round(float(ang), 3), mask=os.path.basename(mfile)))
    print(p, sorted([(r['bbox'], r['angle']) for r in res if r['page'] == p], key=lambda t: (t[0][1] // 500, t[0][0])))
json.dump(res, open(outp, 'w'), indent=1)
