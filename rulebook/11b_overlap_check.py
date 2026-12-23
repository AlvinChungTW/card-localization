# -*- coding: utf-8 -*-
# 排版後的自動檢查：每一行中文的範圍有沒有壓到插圖、框線（去英文底圖上的障礙物），兩段中文有沒有互相重疊，靠左段落有沒有超出原文左緣。
# 只會抓到「障礙物偵測抓得到的圖」；平滑的大色塊（立牌、深色插圖）抓不到，11 預覽仍要逐頁目視。
# usage: py 11b_overlap_check.py [頁碼…]     （在 book.json 所在資料夾執行，讀 plan_v2.json）
import sys, json, importlib.util, os
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
spec = importlib.util.spec_from_file_location('plan10', os.path.join(here, '10_plan.py'))
P10 = importlib.util.module_from_spec(spec); spec.loader.exec_module(P10)
from book import W
PLAN = json.load(open(W('plan_v2.json'), encoding='utf-8'))
pages = [int(a) for a in sys.argv[1:]] or sorted({v['page'] for v in PLAN.values()})
BLK = {b['id']: b for bl in P10.B.values() for b in bl}
bad = 0
for p in pages:
    ob = P10.obstacle(p); rows = []
    for bid, v in PLAN.items():
        if v['page'] != p: continue
        for i, r in enumerate(P10.item_rects(v['items'])):
            x0, y0, x1, y1 = [int(round(t)) for t in r]
            sub = ob[max(0, y0 + 3):max(0, y1 - 3), max(0, x0 + 3):max(0, x1 - 3)]
            frac = float(sub.mean()) if sub.size else 0.0
            if frac > 0.005: print('  p%d %s 第%d行 壓到圖 %.1f%%  %s' % (p, bid, i + 1, 100 * frac, [x0, y0, x1, y1])); bad += 1
            blk = BLK.get(bid)
            if (blk and blk['align'] == 'left' and bid not in P10.LAB and (blk['heading'] or len(blk['lines']) >= 2 or P10.is_body(blk, P10.ZH.get(bid, '')))
                    and x0 < blk.get('ubbox', blk['bbox'])[0] - 3):   # 靠左的標題、內文超出原文左緣（左邊線）：手動微調位移最常造成（一行的圖說可往兩邊對稱延伸，不算）
                print('  p%d %s 第%d行 超出左邊線 %dpx（原文左緣 %d）' % (p, bid, i + 1, blk['bbox'][0] - x0, blk['bbox'][0])); bad += 1
            rows.append((bid, i, (x0, y0, x1, y1)))
    for a in range(len(rows)):
        for c in range(a + 1, len(rows)):
            if rows[a][0] == rows[c][0]: continue
            A, C = rows[a][2], rows[c][2]
            ox = min(A[2], C[2]) - max(A[0], C[0]); oy = min(A[3], C[3]) - max(A[1], C[1])
            if ox > 4 and oy > 4: print('  p%d %s 和 %s 重疊 %dx%d' % (p, rows[a][0], rows[c][0], ox, oy)); bad += 1
print('問題數', bad)
