# -*- coding: utf-8 -*-
"""
量版位＋剪句中圖示（卡牌流程第 8 步）。用「去英文前後的差異」量英文實際的位置：比用規則偵測準，也不會把框線算進去。

usage: py gen_layout.py <工作資料夾>
讀：
  <工作資料夾>/patch_jobs.json   [{key, type, page, x, y, w, h, file}, …]
        x,y,w,h＝卡片在轉正頁面上的範圍；file＝這張卡去英文後的卡片圖（相對工作資料夾，和卡片同尺寸）
  <工作資料夾>/pages_deskew/page_<頁>.png   轉正後、還沒去英文的頁面
  <工作資料夾>/zones_<key>.json   這張卡的區域（和去英文用的 zones 相同，卡片內座標；見 references/removal-methods.md）
寫：
  <工作資料夾>/zh/layout.json     {key: {type, page, origin, size, dividers, regions:[{zone, kind, top, bottom, zx0, zx1, lines, bx0, bx1, by0, by1, cx}], icons}}
  <工作資料夾>/zh/icons/*.png + icons.json   句中圖示（透明背景，id＝<key>#<序號>）
  <工作資料夾>/check/icons_sheet.png         所有圖示的放大總表：逐一核對，字母誤判的要刪掉
'ink' 區域會再依橫向分隔線（暗列佔寬 >40%）切成多段（例：一張卡上下好幾格結果）。

圖示判斷（依版型調整下面的常數）：差異範圍內、只在 ink 區、接近純黑的實心塊。粗體字母（B、K、O…）容易被誤認：
色條、標籤上的粗體字不算（只找 ink 區），並要求塊內夠暗。空心線條圖示填滿率低，可能漏抓，要依原文逐一核對。
"""
import json, os, sys
import numpy as np, cv2

ICON_W = (17, 46)          # 圖示寬（px，300 dpi 卡牌）
ICON_H = (14, 40)          # 圖示高
ICON_FILL = 0.25           # 塊面積 / 外框面積 下限
ICON_DARK = (70, 0.10)     # 外框內灰階 < 70 的比例下限（圖示接近純黑；內文字母不夠暗）
ICON_MIN_Y = 0             # 卡片內 y 小於這個值的不算（例：標題列）
PAD = 3                    # 剪圖示時四周多留的 px


def imread(p):
    return cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)


def imwrite(p, im):
    cv2.imencode(os.path.splitext(p)[1], im)[1].tofile(p)


def icon_bg(C, bx, by, bw, bh):
    """圖示周圍的底色（BGR）：剪下範圍最外一圈的中位數"""
    Cf = C[by - PAD:by + bh + PAD, bx - PAD:bx + bw + PAD].astype(np.float32)
    return np.median(np.concatenate([Cf[0], Cf[-1], Cf[:, 0], Cf[:, -1]]), axis=0)


def cut_icon(C, bx, by, bw, bh):
    """透明背景圖示：依和背景的亮度差算 alpha、反算顏色；只保留圖示本體（alpha > 0.5 的連通塊外擴 2px），
    否則周圍紙紋會以 15～30% 的半透明留在圖層上，成品看得到淡灰線。
    淺底深色、深底淺色、彩色圖示都可以（2026-12-25）：alpha 至少要大到「反算的顏色不超出 0～255」，彩色才不會走色；
    被外框圍住、和底色明顯不同的淺色塊也保留（和底色相同的空心部分維持透明）。"""
    Cf = C[by - PAD:by + bh + PAD, bx - PAD:bx + bw + PAD].astype(np.float32)
    bgc = icon_bg(C, bx, by, bw, bh); Lm = Cf.mean(axis=2); bg = bgc.mean(); lo, hi = np.percentile(Lm, 2), np.percentile(Lm, 98)
    al = np.clip((bg - Lm) / max(bg - lo, 1) if bg - lo >= hi - bg else (Lm - bg) / max(hi - bg, 1), 0, 1)
    need = np.where(Cf < bgc, (bgc - Cf) / np.maximum(bgc, 1), (Cf - bgc) / np.maximum(255 - bgc, 1)).max(axis=2)
    al = np.clip(np.maximum(al, need), 0, 1)
    core = (al > 0.5).astype(np.uint8)
    n, lab = cv2.connectedComponents(1 - core, connectivity=4)
    edge = set(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]).tolist())
    for i in range(1, n):
        if i not in edge and np.abs(np.median(Cf[lab == i], axis=0) - bgc).max() > 25: core[lab == i] = 1
    body = cv2.dilate(core, np.ones((5, 5), np.uint8)) > 0
    al = np.where(body, al, 0)
    col = np.where(al[..., None] > 0.02, (Cf - (1 - al[..., None]) * bgc) / np.maximum(al[..., None], 0.02), 0)
    return np.dstack([np.clip(col, 0, 255), al * 255]).round().astype(np.uint8)


def cap_height(D, INK, icons, ii):
    """圖示同一行英文的大寫字高（px）：同列高度的字母連通塊，取高的那一群的中位數。字母太少回傳 None（排字時就和中文字一樣高）"""
    x, y, w, h = icons[ii]; cy = y + h / 2
    a, b = max(0, int(cy - h)), int(cy + h)
    m = (D & INK)[a:b].copy()
    for bx, by, bw, bh in icons: m[max(0, by - a):max(0, by + bh - a), bx:bx + bw] = False
    n, _, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    hs = [int(s[3]) for s in st[1:] if s[1] <= cy - a <= s[1] + s[3] and 8 <= s[3] <= 1.3 * max(h, 20) and s[4] >= 20 and s[1] > 0 and s[1] + s[3] < b - a]
    if len(hs) < 3: return None
    return round(float(np.median([v for v in hs if v >= 0.8 * np.percentile(hs, 90)])), 1)


def main(wd):
    J = json.load(open(os.path.join(wd, 'patch_jobs.json'), encoding='utf-8'))
    os.makedirs(os.path.join(wd, 'zh', 'icons'), exist_ok=True); os.makedirs(os.path.join(wd, 'check'), exist_ok=True)
    pages = {}
    res = {}; meta = {}; tiles = []
    for j in J:
        k = str(j['key']); x, y, w, h = j['x'], j['y'], j['w'], j['h']; pg = str(j.get('page', 1))
        if pg not in pages:
            pages[pg] = imread(os.path.join(wd, 'pages_deskew', f'page_{pg}.png'))
        C = pages[pg][y:y + h, x:x + w]; CL = imread(os.path.join(wd, j['file']))
        g = cv2.cvtColor(C, cv2.COLOR_BGR2GRAY)
        D = cv2.cvtColor(cv2.absdiff(C, CL), cv2.COLOR_BGR2GRAY) > 25
        D = cv2.morphologyEx(D.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
        # 色條、標籤、標題列（非 ink 區）：只用字母本身（差 >60）。清除範圍邊緣、色條兩端的小改動會把範圍拉寬，置中就偏（曾偏 99px）
        DS = cv2.cvtColor(cv2.absdiff(C, CL), cv2.COLOR_BGR2GRAY) > 60
        DS = cv2.morphologyEx(DS.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
        Z = json.load(open(os.path.join(wd, f'zones_{k}.json'), encoding='utf-8'))
        dark = (g < 110).astype(np.uint8)                              # 橫向分隔線（長暗線）
        hl = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((1, 200), np.uint8))
        rows_hl = np.nonzero(hl.sum(axis=1) > 0.4 * w)[0]
        divs = []
        for r in rows_hl:
            if not divs or r - divs[-1][-1] > 3: divs.append([r])
            else: divs[-1].append(r)
        divs = [int(np.mean(d)) for d in divs]
        regions = []
        for zi, z in enumerate(Z):
            cuts = [z['y0']] + ([d for d in divs if z['y0'] + 10 < d < z['y1'] - 10] if z['kind'] == 'ink' else []) + [z['y1']]
            for a, b in zip(cuts[:-1], cuts[1:]):
                src = D if z['kind'] == 'ink' else DS
                m = np.zeros_like(D); m[a:b, z['x0']:z['x1']] = src[a:b, z['x0']:z['x1']]
                if m.sum() < 30: continue
                pr = m.sum(axis=1); rows = np.nonzero(pr > 3)[0]
                lines = []
                for grp in np.split(rows, np.nonzero(np.diff(rows) > 2)[0] + 1):
                    if len(grp) < 6: continue
                    xs = np.nonzero(m[grp[0]:grp[-1] + 1].any(axis=0))[0]
                    lines.append([int(xs.min()), int(grp[0]), int(xs.max() - xs.min() + 1), int(grp[-1] - grp[0] + 1)])
                if not lines: continue
                x0 = min(l[0] for l in lines); x1 = max(l[0] + l[2] for l in lines)
                regions.append(dict(zone=zi, kind=z['kind'], top=int(a), bottom=int(b), zx0=z['x0'], zx1=z['x1'], lines=lines,
                                    bx0=int(x0), bx1=int(x1), by0=int(lines[0][1]), by1=int(lines[-1][1] + lines[-1][3]),
                                    cx=float(np.median([l[0] + l[2] / 2 for l in lines]))))
        INK = np.zeros(g.shape, bool)
        for z in Z:
            if z['kind'] == 'ink': INK[z['y0']:z['y1'], z['x0']:z['x1']] = True
        dk = cv2.morphologyEx(((g < 120) & D & INK).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(dk)
        icons = []
        for i in range(1, n):
            bx, by, bw, bh, a = st[i]
            if (ICON_W[0] <= bw <= ICON_W[1] and ICON_H[0] <= bh <= ICON_H[1] and a >= ICON_FILL * bw * bh and by >= ICON_MIN_Y
                    and (g[by:by + bh, bx:bx + bw] < ICON_DARK[0]).mean() >= ICON_DARK[1]
                    and bx >= PAD and by >= PAD and bx + bw + PAD <= w and by + bh + PAD <= h):
                icons.append([int(bx), int(by), int(bw), int(bh)])
        icons.sort(key=lambda b: (b[1] // 20, b[0]))
        for ii, (bx, by, bw, bh) in enumerate(icons):
            iid = f'{k}#{ii}'; fn = iid.replace('#', '_') + '.png'
            imwrite(os.path.join(wd, 'zh', 'icons', fn), cut_icon(C, bx, by, bw, bh))
            meta[iid] = dict(file=fn, w=int(bw + 2 * PAD), h=int(bh + 2 * PAD), ih=int(bh), bg=[int(v) for v in icon_bg(C, bx, by, bw, bh)])
            cap = cap_height(D, INK, icons, ii)
            if cap: meta[iid]['cap'] = cap                                 # 原卡文字高：排字時依「圖示／文字」比例放大
            t = np.full((80, 100, 3), 255, np.uint8)
            rr = cv2.resize(C[by - PAD:by + bh + PAD, bx - PAD:bx + bw + PAD], None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)[:64, :100]
            t[:rr.shape[0], :rr.shape[1]] = rr; cv2.putText(t, iid, (2, 76), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1); tiles.append(t)
        res[k] = dict(type=j.get('type', ''), page=pg, origin=[x, y], size=[w, h], dividers=divs, regions=regions, icons=icons)
        print(k, j.get('type', ''), 'div', divs, '| regions', [(r['zone'], r['top'], len(r['lines']), round(r['cx'])) for r in regions], '| icons', len(icons))
    json.dump(res, open(os.path.join(wd, 'zh', 'layout.json'), 'w', encoding='utf-8'), indent=1)
    json.dump(meta, open(os.path.join(wd, 'zh', 'icons', 'icons.json'), 'w', encoding='utf-8'), indent=1)
    if tiles:
        rows = [np.hstack(tiles[i:i + 12] + [np.full((80, 100, 3), 255, np.uint8)] * (12 - len(tiles[i:i + 12]))) for i in range(0, len(tiles), 12)]
        imwrite(os.path.join(wd, 'check', 'icons_sheet.png'), np.vstack(rows))
    print('cards', len(res), '| icons', len(meta))


if __name__ == '__main__':
    main(sys.argv[1])
