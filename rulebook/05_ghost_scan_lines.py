# -*- coding: utf-8 -*-
# 字影檢查：原文字的筆畫位置（行內局部亮背景為準），在去英文圖上是否仍比周圍暗。被標記的多半是紙紋誤判，要逐一目視。
# usage: py 05_ghost_scan_lines.py [底圖資料夾名稱，預設 pages_rm2]   → ghost_<資料夾>.json
import json, sys, cv2, numpy as np
from book import W, KEEP
B = json.load(open(W('blocks_v2.json'), encoding='utf-8')); Z = json.load(open(W('zh_v2.json'), encoding='utf-8'))
src = sys.argv[1] if len(sys.argv) > 1 else 'pages_rm2'
def imread(p): return cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_GRAYSCALE)
bad = []
for p, bl in B.items():
    o = imread(W('pages_orig', f'page_{p}.png')).astype(np.int16); r = imread(W(src, f'page_{p}.png')).astype(np.int16)
    for b in bl:
        if b['id'] in KEEP or b['heading'] or not (Z.get(b['id']) is not None): continue
        for li, (x0, y0, x1, y1) in enumerate(b['lines']):
            O = o[y0:y1, x0:x1]; R = r[y0:y1, x0:x1]
            if O.size == 0: continue
            hi = np.percentile(O, 85); ink = (hi - O) > 50                 # 深色字（淺底）
            if ink.sum() < 30: continue
            hr = np.percentile(R, 85); still = ((hr - R) > 12) & ink
            sc = still.sum() / ink.sum()
            if sc > 0.12: bad.append((b['id'], li, round(float(sc), 2), [x0, y0, x1, y1]))
print(src, 'ghost lines', len(bad))
for x in bad[:40]: print(x)
json.dump(bad, open(W(f'ghost_{src}.json'), 'w'))
