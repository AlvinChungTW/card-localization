# -*- coding: utf-8 -*-
# 【參考程式】外形不規則的大板（下緣有凹口）去掃描黑影。逐欄找最後一個非白列，往上算「比上方金屬框暗 40 以上」的連續像素＝黑影帶（≤14px）。
# 金屬框亮度取上方 30～8 列的第 80 百分位；每欄黑影上緣取左右 ±6 欄中位數；失敗的欄用鄰欄內插。
# 一般圓角卡請用 scripts/shadow_fix.py。範例來源：大張船艦圖板。
#
# 船艦板下緣掃描黑影（外形不規則：下緣有凹口）
# 逐欄：從下往上找到最後一個非白像素 → 往上走過「比上方金屬框暗 40 以上」的連續像素（黑影線），長度 ≤ 12 才當黑影 → 改成紙白，交界 1px 半混合。
# usage: ship_shadow.py <tag>   讀 <tag>/pages_rm/page_N.png 與 patch_jobs.json，輸出 <tag>/shadow_pN/ 與 pages_rm/page_N_sh.png
import sys, json, os, cv2, numpy as np
from imgio import imread, imwrite   # 中文路徑也能讀寫
t = sys.argv[1]
J = json.load(open(f'{t}/patch_jobs.json'))
paper = np.array([254, 254, 254], np.float32)
tiles = []
for p in sorted(set(j['page'] for j in J), key=int):
    P = imread(f'{t}/pages_rm/page_{p}.png')[:, :, :3]
    G = P.astype(np.int16).mean(axis=2); H, W = G.shape
    out = P.copy(); res = []
    os.makedirs(f'{t}/shadow_p{p}', exist_ok=True)
    for j in [j for j in J if j['page'] == p]:
        x, y, w, h = j['x'], j['y'], j['w'], j['h']
        ys0, ys1 = y + h - 70, min(y + h + 25, H)
        X0, X1 = max(x - 5, 0), min(x + w + 5, W)
        R = P[ys0:ys1, X0:X1].astype(np.float32).copy(); g = G[ys0:ys1, X0:X1]
        n = 0
        nC = X1 - X0
        RA = np.full(nC, np.nan); RE = np.full(nC, -1)
        for c in range(40, nC - 40):
            col = g[:, c]
            nz = np.nonzero(col < 235)[0]
            if not len(nz): continue
            r_end = int(nz.max()); RE[c] = r_end
            if r_end < 36: continue
            ref = np.percentile(col[r_end - 30:r_end - 8], 80)            # 金屬框亮度（下方標籤處金屬條只有 ~13px，用高百分位）
            seg = col[r_end - 22:r_end + 1]
            dk = np.nonzero(seg < ref - 40)[0]
            if not len(dk): continue
            rb = r_end - 22 + int(dk.max())
            if r_end - rb > 6: continue
            ra = rb
            while ra - 1 >= 0 and col[ra - 1] < ref - 40: ra -= 1
            if rb - ra + 1 > 14: continue
            RA[c] = ra
        # 平滑（板邊是直線）：成功的欄取 ±6 欄中位數；失敗的欄左右 30px 內有成功欄就內插
        ok = ~np.isnan(RA); idx = np.nonzero(ok)[0]
        RA2 = np.full(nC, np.nan)
        for c in range(40, nC - 40):
            if RE[c] < 36: continue
            if ok[c]:
                win = RA[max(c - 6, 0):c + 7]; RA2[c] = np.median(win[~np.isnan(win)])
            elif len(idx) >= 2:
                k = np.searchsorted(idx, c)
                if 0 < k < len(idx) and idx[k] - idx[k - 1] <= 30:
                    l_, r_ = idx[k - 1], idx[k]; tl = (c - l_) / (r_ - l_)
                    cand = int(round(RA[l_] * (1 - tl) + RA[r_] * tl))
                    if 0 <= RE[c] - cand <= 22: RA2[c] = cand
        # 最後補漏：仍沒有結果的欄，用左右 ±10 欄的中位數當板邊，板邊以下 26px 內比紙暗的像素改白（細灰線、小灰點）
        for c in range(40, nC - 40):
            if not np.isnan(RA2[c]) or RE[c] < 36: continue
            win = RA2[max(c - 10, 0):c + 11]; win = win[~np.isnan(win)]
            if len(win) < 4: continue
            e_ = int(round(np.median(win)))
            rows = np.arange(e_, min(e_ + 26, ys1 - ys0))
            dark = rows[g[rows, c] < 250]
            if len(dark): R[dark, c] = paper; n += len(dark)
        RA = RA2
        for c in range(40, nC - 40):
            if np.isnan(RA[c]): continue
            ra = int(RA[c]); r_end = int(RE[c])
            R[ra:r_end + 1, c] = paper
            R[ra, c] = (P[ys0 + ra - 1, X0 + c].astype(np.float32) + paper) / 2
            n += r_end - ra + 1
            tail = slice(r_end + 1, min(r_end + 5, ys1 - ys0))
            R[tail, c] = np.where((g[tail, c] < 250)[:, None], paper, R[tail, c])
        Ed = np.full(nC, np.nan)
        for c in range(nC):
            win = RA[max(c - 10, 0):c + 11]; win = win[~np.isnan(win)]
            if len(win) >= 4: Ed[c] = np.median(win)
        for c in range(40, nC - 40):
            if np.isnan(Ed[c]): continue
            r0 = int(Ed[c]) + 1
            seg = R[r0:min(r0 + 26, ys1 - ys0), c]
            m_ = seg.mean(axis=1) < 250
            seg[m_] = paper
        patch = np.clip(R, 0, 255).round().astype(np.uint8)
        fn = f"shadow_{j['key']}.png"; imwrite(f'{t}/shadow_p{p}/{fn}', patch)
        out[ys0:ys1, X0:X1] = patch
        res.append(dict(key=j['key'], x=int(X0), y=int(ys0), file=fn, px=int(n)))
        a = P[ys0 + 20:ys1, X0:X1]; b = patch[20:]
        tt = np.vstack([a, b]); tt = cv2.resize(tt, None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA)
        cv2.putText(tt, j['key'], (3, 14), 0, 0.5, (255, 0, 255), 1); tiles.append(tt)
        print(j['key'], 'shadow px', n)
    json.dump(res, open(f'{t}/shadow_p{p}/shadow_jobs.json', 'w'), indent=1)
    imwrite(f'{t}/pages_rm/page_{p}_sh.png', out)
Wm = max(tt.shape[1] for tt in tiles)
imwrite(f'{t}/chk/shadow.png', np.vstack([cv2.copyMakeBorder(tt, 0, 6, 0, Wm - tt.shape[1], cv2.BORDER_CONSTANT, value=(255, 0, 255)) for tt in tiles[:8]]))
