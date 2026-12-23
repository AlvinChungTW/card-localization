# -*- coding: utf-8 -*-
"""
範例（04 之後選用）：去英文後的殘點。標題字型大寫 I 的裝飾點、手寫信的花體筆劃會超出 PDF 字框，清完留在底圖上。
每段譯文的範圍外擴（上方 0.7 行、下方 0.4 行、左右 12px），找仍留著、不碰到更大圖形的孤立小黑點
（面積 ≤800、寬高 ≤60、周圍 6px 內沒有其他深色），用 inpaint 補。（2026-12-22 異教徒規則書）

usage: py speck_fix.py [頁碼…]     在 book.json 所在資料夾執行（或設 BOOK_CONFIG）
→ 直接改 <工作資料夾>/pages_rm2/page_N.png；輸出 <工作資料夾>/chk/speck_pN.png（原圖｜修正前｜修正後）逐一目視。
改之前先備份 pages_rm2。
"""
import sys, os, json, glob
import numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # rulebook/（book.py）
from book import W, CFG
from imgio import imread, imwrite

PAGES = [int(a) for a in sys.argv[1:]]
B = json.load(open(W('blocks_v2.json'), encoding='utf-8'))
Z = {}
for f in sorted(glob.glob(W('zh_[a-z].json'))): Z.update(json.load(open(f, encoding='utf-8')))
KEEP = set(CFG.get('keep', []))
os.makedirs(W('chk'), exist_ok=True); tot = 0
for p, bl in B.items():
    if PAGES and int(p) not in PAGES: continue
    o = imread(W('pages_orig', f'page_{p}.png')); r = imread(W('pages_rm2', f'page_{p}.png')); g = cv2.cvtColor(r, cv2.COLOR_BGR2GRAY)
    keepbox = [b['bbox'] for b in bl if b['id'] in KEEP]
    M = np.zeros(g.shape, np.uint8); hits = []
    for b in bl:
        if b['id'] not in Z or b['id'] in KEEP: continue
        x0, y0, x1, y1 = b['bbox']; h = b['lines'][0][3] - b['lines'][0][1]
        X0, Y0, X1, Y1 = int(max(0, x0 - 12)), int(max(0, y0 - 0.7 * h)), int(min(g.shape[1], x1 + 12)), int(min(g.shape[0], y1 + 0.4 * h))
        sub = g[Y0:Y1, X0:X1]; bg = np.median(sub); dark = (sub < bg - 50).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(dark)
        for k in range(1, n):
            x, y, w, hh, a = st[k]
            if a > 800 or w > 60 or hh > 60 or a < 4: continue
            if x == 0 or y == 0 or x + w >= sub.shape[1] or y + hh >= sub.shape[0]: continue      # 碰到範圍邊緣＝大圖形的一部分
            gx, gy = X0 + x, Y0 + y
            if any(kb[0] - 4 <= gx <= kb[2] + 4 and kb[1] - 4 <= gy <= kb[3] + 4 for kb in keepbox): continue
            oy, ox = min(6, gy), min(6, gx)
            ring = g[gy - oy:gy + hh + 6, gx - ox:gx + w + 6]; comp = np.zeros(ring.shape, bool)
            comp[oy:oy + hh, ox:ox + w] = lab[y:y + hh, x:x + w] == k
            if ((ring < bg - 50) & ~cv2.dilate(comp.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)).sum() > 3: continue   # 不是孤立的點
            M[gy:gy + hh, gx:gx + w] |= (lab[y:y + hh, x:x + w] == k).astype(np.uint8); hits.append((b['id'], gx, gy, w, hh))
    if not hits: continue
    fixed = cv2.inpaint(r, cv2.dilate(M, np.ones((5, 5), np.uint8)) * 255, 4, cv2.INPAINT_TELEA)
    tiles = []
    for bid, x, y, w, hh in hits[:24]:
        xa, ya = max(0, x - 30), max(0, y - 30)
        tiles.append(np.hstack([o[ya:y + hh + 30, xa:x + w + 30], r[ya:y + hh + 30, xa:x + w + 30], fixed[ya:y + hh + 30, xa:x + w + 30]]))
    H = max(t.shape[0] for t in tiles); sheet = np.full((H, sum(t.shape[1] + 6 for t in tiles), 3), 80, np.uint8); cx = 0
    for t in tiles: sheet[:t.shape[0], cx:cx + t.shape[1]] = t; cx += t.shape[1] + 6
    imwrite(W('chk', f'speck_p{p}.png'), sheet); imwrite(W('pages_rm2', f'page_{p}.png'), fixed)
    print('page', p, 'specks', len(hits), [h[0] for h in hits][:12]); tot += len(hits)
print('total', tot)
