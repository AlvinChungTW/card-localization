# -*- coding: utf-8 -*-
"""對比檢查（排字 plan 寫好後、進 GIMP 前跑）：量每段字背後的底色，對比不足就照原色方向加深。
usage: py run_contrast.py plan.json icons.json "<去英文底圖路徑，頁碼用 {p}>" page|card
  page：plan 座標是頁面座標（規則書）
  card：plan 座標是卡片內座標（每張卡有 page、origin、size；rotated=True 的倒轉半邊先轉正再量）
目標：規則字 ≥7:1、斜體 ≥6:1；達不到時停在純黑／純白，不翻成相反色（readability.fix_colour）。
"""
import sys, os, json
import numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from readability import contrast_pass
from zh_engine import load_font

if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    plan_p, icj, bgpat, mode = sys.argv[1:5]
    P = json.load(open(plan_p, encoding='utf-8')); IC = json.load(open(icj, encoding='utf-8'))
    _fc = {}

    def font_fn(w, s):
        if (w, s) not in _fc:
            _fc[(w, s)] = load_font(w, s)
        return _fc[(w, s)]

    def icon_w(s):
        k = s.get('id') or s.get('name')
        return IC[k]['w'] if k in IC else 30

    pages = {}

    def page(p):
        if p not in pages:
            pages[p] = cv2.imdecode(np.fromfile(bgpat.format(p=p), np.uint8), cv2.IMREAD_COLOR)   # 中文路徑也讀得到
        return pages[p]

    def bg_lookup(key, pc, it, x0, y0, x1, y1):
        im = page(pc.get('page', 1))
        if mode == 'card':
            ox, oy = pc['origin']; W, H = pc['size']
            im = im[oy:oy + H, ox:ox + W]
            if pc.get('rotated'):
                im = cv2.rotate(im, cv2.ROTATE_180)
        H_, W_ = im.shape[:2]
        a0, a1 = int(max(0, x0 - 4)), int(min(W_, x1 + 4)); b0, b1 = int(max(0, y0 - 2)), int(min(H_, y1 + 2))
        reg = im[b0:b1, a0:a1].reshape(-1, 3)[:, ::-1]
        return np.median(reg, axis=0) if len(reg) else np.array([255, 255, 255])

    rep = contrast_pass(P, bg_lookup, font_fn, icon_w)
    json.dump(P, open(plan_p, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    low = [r for r in rep if r[3] < 6]
    print('segments', len(rep), '| before <6:1:', len(low), '| min before', min(r[3] for r in rep), '| min after', min(r[4] for r in rep))
    for r in sorted(rep, key=lambda r: r[3])[:6]:
        print('  ', r)
