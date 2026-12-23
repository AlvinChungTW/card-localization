# -*- coding: utf-8 -*-
"""
removal_check.py — 去英文的驗收檢查（補 ghost_scan 抓不到的問題）。每張卡跑一次，被標記的地方放大目視。

逐像素一致只證明「GIMP 裡的圖＝檔案」，不證明清得自然。這幾項是 2026-12-16 Outer Rim 資料庫牌 v1 漏掉、
使用者要求重新檢查才找到的問題，現在固定檢查：
  1. outside   範圍外改動：zones 外擴 3px 以外的像素被改了（傷到圖）。必須 0，或逐一說明（例如字母下緣超出範圍、刻意補掉）。
               範圍邊緣 3px 內的改動（柔化）另列 edge_px，只提示。
  2. strip     色條保真度：色條區（grad／rect／white／strip）「字母以外」的像素和原卡的平均差。
               > 4 表示底色的亮光、漸層被抹平或帶進灰色（應改用 strip_fill.py）。
  3. partial   字母只清掉一部分：原卡的一個字母（連通塊），有的像素改了、有的沒改（15%～85%）。
               常見於文字比清除範圍更靠邊（剩下字母的直畫、g／j 的下緣）。
  4. blotch    紙面淡斑／補壞的塊：紙面區（ink／paper／box）改過的地方，局部亮度和同列附近沒改過的紙差 > 3（面積 ≥ 60px）。
               依偏差排序；≥ 8 算明顯（例：文字框圓角被貼上黑塊、按鈕旁的亮斑）。紙面往白色淡出的漸層、框線旁常是誤判，
               所以一定要看 out_prefix_review.png（前 20 處「原卡｜去英文」放大對照）再決定。輕微的可跑 paper_lumfix.py。
CLI：
    py removal_check.py <orig.png> <removed.png> <zones.json> [out_prefix]
    zones.json：gen_mask 格式（卡片內座標，kind＋x0 y0 x1 y1）。其他 kind（capsule 等）只算進「範圍內」。
    → 印出每項結果；out_prefix_check.png（紅＝範圍外、橘＝色條保真度差、洋紅＝只清一半的字母、青＝淡斑）、
      out_prefix_review.png（被標記處依嚴重度放大對照，目視用）、out_prefix_check.json
函式：check(orig, removed, zones) → dict
"""
import sys, os, json
import numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strip_fill import letter_mask
from paper_lumfix import paper_dev

STRIP = ('grad', 'rect', 'white', 'strip')
PAPER = ('ink', 'paper', 'box')


def _zmask(shape, zones, kinds=None):
    Z = np.zeros(shape[:2], bool)
    for z in zones:
        if kinds is None or z.get('kind') in kinds:
            Z[max(0, z['y0']):z['y1'], max(0, z['x0']):z['x1']] = True
            for ex in z.get('exclude', []):
                Z[ex[1]:ex[3], ex[0]:ex[2]] = False
    return Z


def check(orig, removed, zones, strip_thr=4.0, blotch_thr=3.0):
    O = orig.astype(np.int16); R = removed.astype(np.int16)
    ch = np.abs(O - R).max(2) > 3
    Zall = _zmask(O.shape, zones)
    rep = {}
    # 1. 範圍外改動
    out_all = ch & ~Zall
    out = out_all & ~cv2.dilate(Zall.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)   # 範圍邊緣 3px 內的柔化另計
    ys, xs = np.nonzero(out)
    rep['outside'] = dict(px=int(out.sum()), edge_px=int(out_all.sum() - out.sum()),
                          box=[int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None)
    # 2. 色條保真度
    strips = []
    for z in zones:
        if z.get('kind') not in STRIP:
            continue
        zz = (z['x0'], z['y0'], z['x1'], z['y1'])
        pol = 'light' if z['kind'] == 'white' else 'dark'
        M, _ = letter_mask(orig, zz, pol)
        M = cv2.dilate(M.astype(np.uint8), np.ones((5, 5) if pol == 'dark' else (11, 11), np.uint8)).astype(bool)
        sub = np.zeros_like(M); sub[z['y0']:z['y1'], z['x0']:z['x1']] = True
        nl = sub & ~M
        if nl.sum() < 50:
            continue
        d = float(np.abs(O - R).max(2)[nl].mean())
        strips.append(dict(zone=list(zz), kind=z['kind'], nonletter_diff=round(d, 2), flag=d > strip_thr))
    rep['strip'] = strips
    # 3. 只清掉一部分的字母（深字淺底、亮字深底分開找；只看清除範圍內或碰到範圍邊的字母）
    g = O.min(2).astype(np.uint8); G = O.max(2).astype(np.uint8)
    bgd = cv2.medianBlur(g, 31).astype(int); bgl = cv2.medianBlur(G, 31).astype(int)
    near = cv2.dilate(Zall.astype(np.uint8), np.ones((25, 25), np.uint8)).astype(bool)
    partial = []
    for name, m in (('dark', ((bgd - g.astype(int)) > 45) & (bgd > 150)), ('light', ((G.astype(int) - bgl) > 45) & (bgl < 90))):
        n, l, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if a < 12 or w > 60 or h > 60 or not near[y + h // 2, x + w // 2]:
                continue
            c = ch[y:y + h, x:x + w][l[y:y + h, x:x + w] == i]; f = c.mean(); un = int((~c).sum())
            if 0.15 < f < 0.85 and un >= 10:
                partial.append(dict(box=[int(x), int(y), int(w), int(h)], changed=round(float(f), 2), unchanged_px=un, kind=name))
    rep['partial'] = partial
    # 4. 紙面淡斑（和 paper_lumfix 同一套底色估法：同列附近沒改過的紙）
    Zp = _zmask(O.shape, zones, PAPER)
    blot = []
    if Zp.any():
        dev, C, _ = paper_dev(orig, removed, Zp)
        bm = ((np.abs(dev) > blotch_thr) & (C > 0)).astype(np.uint8)
        n, l, st, _ = cv2.connectedComponentsWithStats(bm, 8)
        for i in range(1, n):
            if st[i, 4] >= 60:
                blot.append(dict(box=[int(v) for v in st[i, :4]], max_dev=round(float(np.abs(dev[l == i]).max()), 1)))
    blot.sort(key=lambda b: -b['max_dev'])
    rep['blotch'] = blot
    rep['blotch_strong'] = sum(1 for b in blot if b['max_dev'] >= 8)
    rep['flags'] = int(rep['outside']['px'] > 0) + sum(s['flag'] for s in strips) + len(partial) + rep['blotch_strong']
    return rep


def review_sheet(orig, removed, rep, top=20):
    """被標記處（依嚴重度）原卡｜去英文 並排放大，給人目視判斷。淡斑在紙面漸層、框線旁常是誤判，要看圖決定。"""
    items = [('outside', rep['outside']['box'] and [rep['outside']['box'][0], rep['outside']['box'][1],
              rep['outside']['box'][2] - rep['outside']['box'][0] + 1, rep['outside']['box'][3] - rep['outside']['box'][1] + 1], 99)] if rep['outside']['box'] else []
    items += [('partial', p['box'], 50) for p in rep['partial']]
    items += [('strip %.1f' % s['nonletter_diff'], [s['zone'][0], s['zone'][1], s['zone'][2] - s['zone'][0], s['zone'][3] - s['zone'][1]], 40) for s in rep['strip'] if s['flag']]
    items += [('blotch %.1f' % b['max_dev'], b['box'], b['max_dev']) for b in rep['blotch']]
    items.sort(key=lambda t: -t[2]); tiles = []
    H, W = orig.shape[:2]
    for lab, (x, y, w, h), _ in items[:top]:
        a, b, c, d = max(0, x - 30), max(0, y - 20), min(W, x + w + 30), min(H, y + h + 20)
        t = np.hstack([orig[b:d, a:c], np.full((d - b, 4, 3), 255, np.uint8), removed[b:d, a:c]])
        s = min(2.0, 700 / t.shape[1]); t = cv2.resize(t, None, fx=s, fy=s)
        t = cv2.copyMakeBorder(t, 16, 4, 0, max(0, 700 - t.shape[1]), cv2.BORDER_CONSTANT, value=(255, 255, 255))[:, :700]
        cv2.putText(t, '%s @%d,%d' % (lab, x, y), (2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 255), 1); tiles.append(t)
    return np.vstack(tiles) if tiles else None


def overlay(removed, rep):
    v = removed.copy()
    if rep['outside']['box']:
        x0, y0, x1, y1 = rep['outside']['box']; cv2.rectangle(v, (x0 - 3, y0 - 3), (x1 + 3, y1 + 3), (0, 0, 255), 2)
    for s in rep['strip']:
        if s['flag']:
            x0, y0, x1, y1 = s['zone']; cv2.rectangle(v, (x0, y0), (x1, y1), (0, 140, 255), 2)
    for p in rep['partial']:
        x, y, w, h = p['box']; cv2.rectangle(v, (x - 4, y - 4), (x + w + 4, y + h + 4), (255, 0, 255), 2)
    for b in rep['blotch']:
        x, y, w, h = b['box']; cv2.rectangle(v, (x - 3, y - 3), (x + w + 3, y + h + 3), (255, 255, 0), 2)
    return v


if __name__ == '__main__':
    from imgio import imread, imwrite
    o, r, zj = sys.argv[1:4]; outp = sys.argv[4] if len(sys.argv) > 4 else os.path.splitext(r)[0]
    O = imread(o)[:, :, :3]; R = imread(r)[:, :, :3]
    rep = check(O, R, json.load(open(zj, encoding='utf-8')))
    imwrite(outp + '_check.png', overlay(R, rep))
    sh = review_sheet(O, R, rep)
    if sh is not None: imwrite(outp + '_review.png', sh)
    json.dump(rep, open(outp + '_check.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('outside px', rep['outside']['px'], '(edge', rep['outside']['edge_px'], ')', '| strip', [(s['zone'][:2], s['nonletter_diff']) for s in rep['strip'] if s['flag']],
          '| partial', len(rep['partial']), '| blotch', len(rep['blotch']), '(>=8:', rep['blotch_strong'], ') | FLAGS', rep['flags'])
