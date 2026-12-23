# -*- coding: utf-8 -*-
"""
旋轉的小標記（膠囊形外框裡的直排英文，例：骰面標記 BLANK）清字，並算出中文直排的置中點。

為什麼不用一般方法：字母比外框還暗，「暗像素」判斷會把字和框混在一起；修補會把粗外框的黑拉進來。
做法：在搜尋範圍內找膠囊外框（最大的暗連通塊，高 > min_h、寬 > min_w）→ 逐列找最左、最右的深色段（左右框），
只處理兩框之間；上下圓頭內部用填洞補上；字母（灰階 < 135，外擴 1px）用內部中位色填平，0.7px 柔化。
中文直排的置中點＝左右框之間的「內部中心」再 +1px（左框較粗時，用外框中心會偏左約 3px）。

usage: py capsule_label_clear.py <去英文後的頁面.png> <輸出資料夾> <名稱> sx0 sy0 sx1 sy1 [min_h min_w]
    sx0..sy1：搜尋範圍（頁面座標，框住一個膠囊即可）
輸出：<輸出資料夾>/<名稱>_capsule.png（補丁，貼在 x,y）＋ <名稱>_capsule.json（x, y, w, h, cx, cy, med 底色）
接著：GIMP paste_patch(im, 頁碼, png, x, y) → 逐像素驗證 → add_vertical_label(im, 卡片群組, '空白', cx, cy)；
    字色用 readability.fix_colour 照原方向加深到 7:1（膠囊底色偏深時，預設 #151515 常只有 6.2～6.5）。
"""
import sys, os, json
import numpy as np, cv2


def clear_capsule(page, sx0, sy0, sx1, sy1, min_h=80, min_w=25):
    reg = page[sy0:sy1, sx0:sx1].astype(float)
    g = cv2.cvtColor(reg.astype(np.uint8), cv2.COLOR_BGR2GRAY)
    dark = (g < 100).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(dark, 8)
    cand = [i for i in range(1, n) if st[i, 3] > min_h and st[i, 2] > min_w]
    if len(cand) != 1:
        raise RuntimeError('膠囊外框要剛好 1 個，找到 %d 個：%s' % (len(cand), [tuple(st[i]) for i in range(1, n)][:8]))
    i = cand[0]; bx, by, bw, bh = [int(v) for v in st[i, :4]]
    frame = lab == i
    interior = np.zeros_like(frame); inl, inr = [], []
    for r in range(by, by + bh):
        cols = np.nonzero(frame[r])[0]
        if len(cols) == 0: continue
        runs = np.split(cols, np.nonzero(np.diff(cols) > 1)[0] + 1)
        if len(runs) < 2: continue                          # 上下圓頭：只有一段框
        a, b = runs[0][-1] + 1, runs[-1][0]
        interior[r, a:b] = True; inl.append(a); inr.append(b)
    filled = cv2.morphologyEx(frame.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    ff = filled.copy(); h_, w_ = ff.shape; m = np.zeros((h_ + 2, w_ + 2), np.uint8)
    cv2.floodFill(ff, m, (0, 0), 1)
    interior |= (ff == 0) & ~frame                          # 圓頭內部
    letters = interior & (g < 135)
    letters = cv2.dilate(letters.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & interior
    med = np.median(reg[interior & ~letters], axis=0)
    soft = cv2.GaussianBlur(letters.astype(float), (0, 0), 0.7) * interior
    out = reg * (1 - soft[..., None]) + med * soft[..., None]
    patch = np.clip(np.round(out[by:by + bh, bx:bx + bw]), 0, 255).astype(np.uint8)
    cx = float(np.median(inl) + np.median(inr)) / 2 + sx0 + 1
    cy = sy0 + by + bh / 2
    return patch, dict(x=sx0 + bx, y=sy0 + by, w=bw, h=bh, cx=cx, cy=float(cy), med=[int(round(v)) for v in med[::-1]],
                       letters_px=int(letters.sum()))


if __name__ == '__main__':
    src, outd, name = sys.argv[1:4]
    sx0, sy0, sx1, sy1 = map(int, sys.argv[4:8])
    mh, mw = (int(sys.argv[8]), int(sys.argv[9])) if len(sys.argv) > 9 else (80, 25)
    page = cv2.imdecode(np.fromfile(src, np.uint8), cv2.IMREAD_COLOR)
    patch, info = clear_capsule(page, sx0, sy0, sx1, sy1, mh, mw)
    os.makedirs(outd, exist_ok=True)
    fn = os.path.join(outd, f'{name}_capsule.png'); cv2.imencode('.png', patch)[1].tofile(fn)
    info['file'] = fn
    json.dump(info, open(os.path.join(outd, f'{name}_capsule.json'), 'w', encoding='utf-8'), indent=1)
    print(json.dumps(info, ensure_ascii=False))
