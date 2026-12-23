# -*- coding: utf-8 -*-
# 【參考程式】紋理補丁（去英文方法：大塊金屬紋理＋凹板，平色會很明顯）。
# 逐列明暗由左右未改像素內插＋同列高頻紋理（σ=10，左右鏡像拼接）＋6px 邊緣融合。
# 紋理來源要選同列最平滑的一段（高頻標準差最小、避開旋鈕），高頻截在 ±2.5σ，否則旋鈕形狀會被複製成鬼影。
# 範例來源：船艦卡的船名列，fills.json／reg.json 的格式見程式。
#
import sys, os, json
import numpy as np, cv2
import sys as _sys, os as _os; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..', 'scripts'))
from imgio import imread, imwrite   # 中文路徑也能讀寫
# usage: name_patch.py pages_dir fills.json reg.json out_dir
src, fj, rj, outd = sys.argv[1:5]
os.makedirs(outd, exist_ok=True)
F = json.load(open(fj)); REG = json.load(open(rj))
org = {(r['page'], r['idx']): r['origin'] for r in REG}
E = 6            # blend band around the old flat patch
SIG = 10         # high-pass sigma for texture
manifest = []
for p in range(1, 8):
    im = imread(os.path.join(src, f'page_{p}.png'))[:, :, :3].astype(np.float32)
    for f in F[str(p)]:
        if f['kind'] != 'name': continue
        x0, y0, w, h = f['rect']
        ox, oy = org[(p, f['card'])]
        X0, Y0, X1, Y1 = x0 - E, y0 - E, x0 + w + E, y0 + h + E
        H, W = Y1 - Y0, X1 - X0
        # 1) brightness/colour per row from untouched pixels just left/right of the region
        Lp = np.median(im[Y0:Y1, X0 - 14:X0 - 2], axis=1)          # (H,3)
        Rp = np.median(im[Y0:Y1, X1 + 2:X1 + 14], axis=1)
        Lp = cv2.GaussianBlur(Lp[:, None, :], (1, 5), 0)[:, 0, :]
        Rp = cv2.GaussianBlur(Rp[:, None, :], (1, 5), 0)[:, 0, :]
        t = np.linspace(0, 1, W)[None, :, None]
        base = Lp[:, None, :] * (1 - t) + Rp[:, None, :] * t
        # 2) fine texture: same rows, from the left side of the bar (card x 880..1150)
        sx0, sx1 = ox + 880, ox + 1150
        S = im[Y0:Y1, sx0:sx1]
        hp = S - cv2.GaussianBlur(S, (0, 0), SIG)
        tiles, k = [], 0
        while sum(a.shape[1] for a in tiles) < W:
            tiles.append(hp if k % 2 == 0 else hp[:, ::-1]); k += 1
        tex = np.concatenate(tiles, axis=1)[:, :W]
        patch = np.clip(base + tex, 0, 255)
        # 3) alpha: 1 over the old flat patch, linear ramp to 0 across the E band
        ay = np.minimum(np.arange(H) + 1, H - np.arange(H)) / float(E + 1)
        ax = np.minimum(np.arange(W) + 1, W - np.arange(W)) / float(E + 1)
        a = np.clip(np.minimum(ay[:, None], ax[None, :]), 0, 1)[:, :, None]
        orig = im[Y0:Y1, X0:X1]
        comp = np.clip(a * patch + (1 - a) * orig, 0, 255).round().astype(np.uint8)
        im[Y0:Y1, X0:X1] = comp
        fn = f'name_p{p}_c{f["card"]}.png'
        imwrite(os.path.join(outd, fn), comp)
        manifest.append(dict(page=p, card=f['card'], file=fn, x=int(X0), y=int(Y0), w=int(W), h=int(H)))
    imwrite(os.path.join(outd, f'page_{p}.png'), im.astype(np.uint8))
json.dump(manifest, open(os.path.join(outd, 'manifest.json'), 'w'), indent=1)
print(len(manifest), 'patches')
