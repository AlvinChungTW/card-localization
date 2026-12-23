# -*- coding: utf-8 -*-
# 驗收：去英文圖與原圖的差異，凡落在「PDF 文字外框（含圖示字元）外擴 8px」以外的改動＝可能傷到圖，列出逐一目視。
# 目標是 0 處（或每一處都說明原因，例：PDF 抓不到逐字位置的插圖標題、句中圖片圖示）。
# usage: py 06_damage_check.py [底圖資料夾名稱，預設 pages_rm2]   → dmg_<資料夾>_N.png（原圖｜去英文 並排）
import os, cv2, numpy as np
import pymupdf as fitz
import sys
from book import W, S, PDF
src = sys.argv[1] if len(sys.argv) > 1 else 'pages_rm2'
DOC = fitz.open(PDF)
def imread(p): return cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
def imwrite(p, im): cv2.imencode(os.path.splitext(p)[1], im)[1].tofile(p)
rep = {}; tiles = []
for p in range(1, len(DOC) + 1):
    if not os.path.exists(W(src, f'page_{p}.png')): continue
    o = imread(W('pages_orig', f'page_{p}.png')); r = imread(W(src, f'page_{p}.png'))
    d = (np.abs(o.astype(int) - r.astype(int)).max(axis=2) > 25).astype(np.uint8)
    T = np.zeros(d.shape, np.uint8)
    for blk in DOC[p - 1].get_text('rawdict')['blocks']:
        for l in blk.get('lines', []):
            for sp in l['spans']:
                for c in sp['chars']:
                    x0, y0, x1, y1 = [int(round(v * S)) for v in c['bbox']]
                    T[max(0, y0 - 8):y1 + 8, max(0, x0 - 8):x1 + 8] = 1
    out = d & (1 - T)
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(out, np.ones((9, 9), np.uint8)))
    regs = [st[i].tolist() for i in range(1, n) if (out[lab == i]).sum() > 150]
    rep[p] = regs
    for x, y, w, h, a in regs:
        X0, Y0 = max(0, x - 25), max(0, y - 25); X1, Y1 = min(o.shape[1], x + w + 25), min(o.shape[0], y + h + 25)
        t = np.hstack([o[Y0:Y1, X0:X1], np.full((Y1 - Y0, 6, 3), 255, np.uint8), r[Y0:Y1, X0:X1]])
        sc = min(1.0, 900 / t.shape[1], 200 / t.shape[0]); t = cv2.resize(t, None, fx=sc, fy=sc)
        cv2.putText(t, f'p{p}', (2, 12), 0, 0.4, (0, 0, 255), 1)
        tiles.append(cv2.copyMakeBorder(t, 2, 2, 0, 900 - t.shape[1], cv2.BORDER_CONSTANT, value=(70, 70, 70)))
print({p: len(v) for p, v in rep.items()}, 'total', sum(len(v) for v in rep.values()))
k = 0; cur = []; H = 0
for t in tiles:
    cur.append(t); H += t.shape[0]
    if H > 1200: imwrite(W(f'dmg_{src}_{k}.png'), np.vstack(cur)); k += 1; cur = []; H = 0
if cur: imwrite(W(f'dmg_{src}_{k}.png'), np.vstack(cur)); k += 1
print('sheets', k)
