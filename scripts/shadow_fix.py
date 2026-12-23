import sys, json, os
import numpy as np, cv2
from imgio import imread, imwrite   # 中文路徑也能讀寫
# Remove the scanner shadow along the bottom edge of each card.
# 1) true bottom edge  = median row where the card colour ends (top of the dark band), right/middle columns
# 2) bottom corners    = the card's own TOP corner profile (no shadow there), mirrored vertically
# 3) outside that outline, in the bottom strip, every unsaturated pixel darker than paper -> paper white;
#    the 1-px ring just outside the outline is blended 50/50 for a soft (anti-aliased) edge.
# usage: shadow_fix.py page.png jobs.json out_dir [--dark-frame] [--left-corner] [--grey-frame] [--deep] [--bottom-sides]
#   --dark-frame : cards whose bottom frame is itself dark (e.g. character cards' metal bar); the shadow is
#                  then a soft grey halo under the card, and the edge is taken from the end of the dark frame.
page, jj, outd = sys.argv[1:4]
DARK_FRAME = '--dark-frame' in sys.argv[4:]
# --left-corner : the top-right corner holds a light element (e.g. a white price tag), so its measured
#                 rounding is wrong; both bottom corners then use the top-LEFT corner profile.
LEFT_CORNER = '--left-corner' in sys.argv[4:]
# --grey-frame : the card's bottom frame is unsaturated grey metal (e.g. ship market cards); the shadow is a
#                darker grey band right under it, so colour (saturation) cannot separate them.
GREY_FRAME = '--grey-frame' in sys.argv[4:]
# --deep : the shadow reaches further below the edge (a faint line stays under a corner); clean 24 px instead of 16
DEEP = '--deep' in sys.argv[4:]
# --bottom-sides : measure the left/right card edges just above the bottom corners instead of at mid height.
#                  Use when the card OUTLINE is slightly tilted after deskewing by interior edges (scanner
#                  bias, e.g. some market cards: up to 0.35 deg) - otherwise a bottom corner gets cut off.
BOTTOM_SIDES = '--bottom-sides' in sys.argv[4:]
P = imread(page)[:, :, :3]; J = json.load(open(jj)); os.makedirs(outd, exist_ok=True)
H, W = P.shape[:2]
G = P.astype(np.int16).mean(axis=2); SAT = P.max(axis=2).astype(np.int16) - P.min(axis=2)
paper = np.array([254, 254, 254], np.float32)
res = []
for j in J:
    x, y, w, h = j['x'], j['y'], j['w'], j['h']
    # card side edges at mid height
    mid = slice(y + h - 150, y + h - 70) if BOTTOM_SIDES else slice(y + h // 3, y + 2 * h // 3)
    colcard = ((G[mid, x - 10:x + w + 10] < 235) | (SAT[mid, x - 10:x + w + 10] > 45)).mean(axis=0) > 0.9
    if BOTTOM_SIDES:                                     # the light grey side halo (G 180-235, unsaturated) is not card
        cs_ = ((G[mid, x - 10:x + w + 10] < 180) | (SAT[mid, x - 10:x + w + 10] > 45)).mean(axis=0) > 0.9
        if cs_.sum() > 0.8 * w: colcard = cs_
    cs = np.nonzero(colcard)[0]; xl, xr = x - 10 + cs.min(), x - 10 + cs.max()
    # top edge and top-corner insets
    rowcard = ((G[y - 10:y + 40, xl + 60:xr - 60] < 235) | (SAT[y - 10:y + 40, xl + 60:xr - 60] > 45)).mean(axis=1) > 0.9
    yt = y - 10 + int(np.nonzero(rowcard)[0].min())
    insL, insR = [], []
    for d in range(40):
        row = (G[yt + d, xl - 2:xr + 3] < 235) | (SAT[yt + d, xl - 2:xr + 3] > 45)
        idx = np.nonzero(row)[0]
        insL.append(max(0, int(idx.min()) - 2) if len(idx) else 40); insR.append(max(0, (xr + 2 - xl) - int(idx.max())) if len(idx) else 40)
    for ins in (insL, insR):                             # a light element on the top row -> outlier inset; smooth it
        for d in (2, 1, 0):
            if ins[d] > ins[d + 1] + 15: ins[d] = ins[d + 1] + max(0, ins[d + 1] - ins[d + 2])
    if LEFT_CORNER:
        insR = list(insL)   # top-right corner has a light element (price tag) -> mirror the top-left profile
    # bottom edge: top of the dark band, measured on coloured columns of the right half
    tops = []
    if DARK_FRAME:
        # the card's own bottom frame is dark (metal); the shadow is a soft light-grey halo below it.
        # true bottom edge = one row below the last clearly dark row (G < 120), per column.
        for c in range(xl + 80, xr - 80, 3):
            col = slice(y + h - 60, min(y + h + 20, H))
            dk = np.nonzero(G[col, c] < 120)[0]
            if len(dk): tops.append(y + h - 60 + int(dk.max()) + 1)
    if GREY_FRAME:
        # the card's own bottom frame is unsaturated grey; the shadow is a darker band right under it.
        # edge = top of the LAST dark run (darker than the frame by >45) near the bottom, per column.
        for c in range(xl + 80, xr - 80, 3):
            col = slice(y + h - 50, min(y + h + 14, H)); gg = G[col, c]
            frame = np.median(G[y + h - 50:y + h - 30, c])
            dk = np.nonzero(gg < frame - 45)[0]
            if len(dk) == 0: continue
            b = dk.max(); r = b
            while r > 0 and gg[r - 1] < frame - 45: r -= 1
            if b - r <= 12: tops.append(y + h - 50 + r)
    tcols = []
    for c in (range((xl + 60) if BOTTOM_SIDES else (x + w // 2), xr - 60, 3) if not (DARK_FRAME or GREY_FRAME) else []):
        col = slice(y + h - 50, min(y + h + 14, H))
        gg = G[col, c]; ss = SAT[col, c]
        dk = np.nonzero((gg < 140) & (ss < 45))[0]
        if len(dk) == 0: continue
        b = dk.max(); r = b
        while r > 0 and ss[r] <= 45: r -= 1
        if b - r <= 18: tops.append(y + h - 50 + r + 1); tcols.append(c)
    if len(tops) < 20:
        print(j['key'], 'no shadow found'); continue
    yb = int(np.median(tops))                           # first row below the card body
    slope = 0.0
    if BOTTOM_SIDES and len(tcols) >= 20:               # tilted outline: bottom edge as a sloped line (robust fit)
        tc = np.array(tcols, float); tt = np.array(tops, float)
        for _ in range(3):
            k_, b_ = np.polyfit(tc, tt, 1); ok_ = np.abs(tt - (k_ * tc + b_)) <= 2.0
            if ok_.sum() < 15: break
            tc, tt = tc[ok_], tt[ok_]
        slope = float(k_); yb = int(round(k_ * (xl + xr) / 2.0 + b_))
    ybc = lambda c: yb + slope * (c - (xl + xr) / 2.0)   # bottom edge at column c
    if BOTTOM_SIDES:                                     # actual bottom-corner shape (saturated pixels); keep the more conservative
        for side, ins in (('L', insL), ('R', insR)):
            for d in range(40):
                rr_ = int(round(ybc(xl if side == 'L' else xr))) - 1 - d
                if rr_ < 0 or rr_ >= H: continue
                seg = SAT[rr_, xl - 10:xl + 70] > 45 if side == 'L' else SAT[rr_, xr - 69:xr + 11] > 45
                if not seg.any(): continue
                m_ = (int(np.nonzero(seg)[0].min()) - 10) if side == 'L' else (xr + 10 - (xr - 69 + int(np.nonzero(seg)[0].max())) - 10 + 0)
                ins[d] = max(0, min(ins[d], m_))
    # card outline in the strip
    y0, y1 = yb - 40 - 4, min(yb + 4 + (26 if DARK_FRAME else (24 if (DEEP or BOTTOM_SIDES) else 16)), H)
    SIDE = 20 if BOTTOM_SIDES else 6                      # --bottom-sides: also clean the side halo next to the corners
    X0, X1 = xl - SIDE, xr + SIDE + 1
    inside = np.zeros((y1 - y0, X1 - X0), bool)
    for r in range(y1 - y0):
        for side, cc0, cc1 in (('L', xl, (xl + xr) // 2), ('R', (xl + xr) // 2 + 1, xr)):
            ybs = int(round(ybc(xl if side == 'L' else xr)))      # corner rows follow the edge at that side
            d = (ybs - 1) - (y0 + r)
            if d < 0: continue
            if side == 'L':
                a = insL[d] if d < 40 else 0; inside[r, (xl + a) - X0:cc1 - X0 + 1] = True
            else:
                b = insR[d] if d < 40 else 0; inside[r, cc0 - X0:(xr - b) - X0 + 1] = True
    R = P[y0:y1, X0:X1].astype(np.float32).copy()
    g = G[y0:y1, X0:X1]; s = SAT[y0:y1, X0:X1]
    ring = (cv2.dilate(inside.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & ~inside
    rows_ = np.arange(y1 - y0)[:, None] + y0; cols_ = np.arange(X1 - X0)[None, :] + X0
    below = rows_ >= ybc(cols_)                                  # under the card: all paper
    corner = (rows_ >= ybc(cols_) - 40) & (cols_ >= xl - SIDE + 6) & (cols_ <= xr + SIDE - 6)  # rounded-corner zone (+ side halo)
    shadow = ~inside & (below | (corner & (s < 45) & (g < 252)))
    R[shadow] = paper
    if BOTTOM_SIDES:                                     # beside the card the halo continues upward: fade in, no step at the patch top
        sidecol = (cols_ < xl) | (cols_ > xr)
        wgt = np.clip((rows_ - y0) / 20.0, 0, 1)[..., None] * np.ones((1, X1 - X0, 1))
        fz = shadow & sidecol & (wgt[..., 0] < 1)
        orig_ = P[y0:y1, X0:X1].astype(np.float32)
        R[fz] = wgt[fz] * paper + (1 - wgt[fz]) * orig_[fz]
    near = cv2.dilate(np.where(inside[..., None], P[y0:y1, X0:X1], 0).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
    rr = ring & shadow
    R[rr] = (near[rr] + paper) / 2
    fn = f"shadow_{j['key']}.png"; imwrite(os.path.join(outd, fn), np.clip(R, 0, 255).round().astype(np.uint8))
    res.append(dict(key=j['key'], x=int(X0), y=int(y0), file=fn, edge=yb, px=int(shadow.sum())))
    print(j['key'], 'bottom edge', yb, 'slope', round(slope, 4), 'card x', (xl, xr), 'corner inset', insL[:12], 'px', int(shadow.sum()))
json.dump(res, open(os.path.join(outd, 'shadow_jobs.json'), 'w'), indent=1)
