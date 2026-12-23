# -*- coding: utf-8 -*-
"""
範例（04 之後選用）：純色便條框（圖解說明框）裡的字，04 的 boxfill 在框底附近會從框外的插圖借色，
留下淡淡的字形色塊（ghost_scan 抓得到）。框是平塗的 → 框內被清掉的像素一律填「同框沒改動像素的中位色」。
（2026-12-22 異教徒規則書：黃色便條框）

usage: py callout_fix.py <框的底色 hex，例 ffda9b> [Lab 距離門檻，預設 16]
       在 book.json 所在資料夾執行（或設 BOOK_CONFIG）；直接改 <工作資料夾>/pages_rm2/page_N.png，列出每頁修正的框數與像素。
改之前先備份 pages_rm2；改完重跑 05、06 驗收。
"""
import sys, glob, os, re
import numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # rulebook/（book.py）
from book import W
from imgio import imread, imwrite

hexc = sys.argv[1].lstrip('#'); thr = float(sys.argv[2]) if len(sys.argv) > 2 else 16
REF = np.array([int(hexc[4:6], 16), int(hexc[2:4], 16), int(hexc[0:2], 16)], np.uint8)        # BGR
refl = cv2.cvtColor(REF.reshape(1, 1, 3), cv2.COLOR_BGR2LAB).astype(float)[0, 0]
tot = 0
for f in sorted(glob.glob(W('pages_rm2', 'page_*.png')), key=lambda s: int(re.findall(r'\d+', os.path.basename(s))[0])):
    p = re.findall(r'\d+', os.path.basename(f))[0]
    a = imread(W('pages_orig', f'page_{p}.png')); r = imread(f)
    lab = cv2.cvtColor(a, cv2.COLOR_BGR2LAB).astype(float)
    near = (np.sqrt(((lab - refl) ** 2).sum(2)) < thr).astype(np.uint8)
    box = cv2.morphologyEx(near, cv2.MORPH_CLOSE, np.ones((31, 31), np.uint8))            # 把框內的字包進來
    n, lb, st, _ = cv2.connectedComponentsWithStats(box)
    changed = np.abs(a.astype(int) - r.astype(int)).max(2) > 0
    nb = npx = 0
    for k in range(1, n):
        x, y, w, h, ar = st[k]
        if ar < 8000 or w < 150 or h < 50: continue
        comp = lb == k
        ff = np.pad(comp.astype(np.uint8), 1); fm = np.zeros((ff.shape[0] + 2, ff.shape[1] + 2), np.uint8)
        cv2.floodFill(ff, fm, (0, 0), 1); comp = comp | (ff[1:-1, 1:-1] == 0)               # 補洞
        inner = cv2.erode(comp.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)    # 離框線 3px 以上
        clean = inner & ~changed & (near > 0)
        if clean.sum() < 500: continue
        fix = inner & changed
        if not fix.any(): continue
        r[fix] = np.median(r[clean], axis=0).round().astype(np.uint8); nb += 1; npx += int(fix.sum())
    if nb: imwrite(f, r); print('page', p, 'boxes', nb, 'px', npx); tot += npx
print('total px', tot)
