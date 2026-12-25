# -*- coding: utf-8 -*-
"""
卡牌排字 plan 範本（卡牌流程第 10 步）。複製到工作資料夾，依版型改 LAYOUTS 裡的函式。

usage: py plan_template.py <工作資料夾> [卡片key…]     （給 key 時只更新那幾張，其餘保留）
讀：<工作資料夾>/zh/layout.json（gen_layout.py）、zh/content.json（翻譯稿）、zh/icons/icons.json、
    <工作資料夾>/<BASE_PATTERN>（去英文後的頁面，對比檢查量底色用）
寫：<工作資料夾>/zh/plan_v1.json → GIMP 端 render_plan(im, plan, icon_dir, card_local=True)

座標一律用「卡片內座標」（layout.json 的 regions 就是），render_plan(card_local=True) 會加上 origin 換回頁面座標；
rotated=True 的倒轉半邊在轉正座標排好，GIMP 端會轉 180 度（仍是可編輯文字圖層）。

排字原則（SKILL「品質原則」）：
- 每區從起始字級往下試，用放得下的最大字級；同一張卡（最好同一版型）的同類區塊統一字級 → 先算 fit，再取最小值。
- 規則字從 32px 往下試；一般行距到不了 32px 時改用緊行距（1.25／段距 0.30）再試、取大的（block()、multi()）；
  規則字下限 26px；斜體台詞比規則字小 2px，用斜體區分、不用淡色。
- 卡牌種類標籤、內文小標題 [h] 一律 34px 粗體。
- 圖示跟著字級、照原卡「圖示／文字」比例放大（zh_engine.icon_size，讀 icons.json 的 ih、cap）；排完跑 scripts/icon_check.py。
- 圖示放大後自動銳化、校正不透明度（icon_sharpen.run），輸出的 plan 已指向 zh/icons/sized/；render_plan 的 icon_dir 仍給 zh/icons。
- 排完跑對比檢查（contrast_pass）：規則字 ≥7:1、斜體 ≥6:1，達不到就照原色方向停在純黑／純白，不翻色。
"""
import sys, os, json
import numpy as np, cv2
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'scripts'))      # SKILL 的 scripts/（範本複製出去後，改成 SKILL 的實際路徑）
from zh_engine import Engine, load_font
from readability import contrast_pass
import icon_sharpen

WD = sys.argv[1]; ONLY = set(sys.argv[2:])
BASE_PATTERN = 'pages_rm/page_{p}.png'          # 去英文（含去黑影）後的頁面
L = json.load(open(os.path.join(WD, 'zh', 'layout.json'), encoding='utf-8'))
C = json.load(open(os.path.join(WD, 'zh', 'content.json'), encoding='utf-8'))
ICON = json.load(open(os.path.join(WD, 'zh', 'icons', 'icons.json'), encoding='utf-8'))

# 樣式表：size 是起始（最大）字級；顏色起始就用深色，對比檢查會再加深
ST = dict(
    rule=dict(weight='Regular', size=32, color='#1c1c24'),
    label=dict(weight='Bold', size=32, color='#0e0f18'),      # [b]…[/b]
    head=dict(weight='Bold', size=34, color='#1a1b28'),       # [h]…[/h] 內文小標題：34px
    quote_color='#2e2e36',                                    # [i]…[/i] 斜體台詞（不可淡）
    title=dict(weight='Black', size=40, color='#16192b'),     # 卡名（淺底深字；深底白字的版型改成 #f2f2f2）
    tag=dict(weight='Bold', size=34, color='#241c05'),        # 卡牌種類標籤：34px
    name=dict(weight='Black', size=38, color='#140f02'),
    btn=dict(weight='Bold', size=30, color='#141414'),        # 按鈕
)
eng = Engine(styles=ST, icons=ICON)


def regs(lay, z):
    return [r for r in lay['regions'] if r['zone'] == z]


def union(rs):
    return dict(bx0=min(r['bx0'] for r in rs), bx1=max(r['bx1'] for r in rs), by0=min(r['by0'] for r in rs),
                by1=max(r['by1'] for r in rs), top=min(r['top'] for r in rs), bottom=max(r['bottom'] for r in rs),
                zx0=rs[0]['zx0'], zx1=rs[0]['zx1'], cx=float(np.median([r['cx'] for r in rs])))


def single(markup, style, cx, cy, max_w, role, box=None):
    """單行（卡名、標籤、按鈕）：放不下 max_w 就縮字。box＝(上緣, 下緣)：色條／標題框，旁邊的圖示放大後不可超出（上下各留 4px）"""
    lim = 2 * min(cy - box[0], box[1] - cy) - 8 if box else None
    it = eng.single_line(markup, style, cx, cy, max_w=max_w, icon_max_h=lim); it['role'] = role; return it


LEADS = ((1.38, 0.45), (1.25, 0.30))   # 一般行距／段距 → 到不了最大字級時改用的緊行距（不要再緊：使用者選過 32px／1.25，沒選 34px／1.22）


def block(pars, cx, maxw, top, bot, anchor, mode, role, base_size=32, min_size=24):
    """段落區塊：從 base_size 往下試。一般行距到不了 base_size 時，改用較緊的行距、段距再試，取字級大的
    （不是只在 <26px 才救：高度卡住、左右還有空間時，縮行距通常能多 2～3px，例：步驟卡 29px → 32px）"""
    best = None
    for L, G in LEADS:
        items, size = eng.layout_block(pars, cx, maxw, top, bot, anchor, mode, base_size=base_size, min_size=min_size, leading=L, par_gap=G)
        if best is None or size > best[1]:
            best = (items, size)
        if size >= base_size:
            break
    items, size = best
    for it in items: it['role'] = role
    return items, size


def multi(specs, base_size=32, min_size=24):
    """同一張卡的同類區塊統一字級：每種行距各算一次全部區塊的最小字級，取大的那組。
    specs：[(pars, cx, maxw, top, bot, anchor, mode, role), ...]"""
    best = None
    for L, G in LEADS:
        u = min(eng.layout_block(p, cx, mw, t, b, a, m, base_size=base_size, min_size=min_size, leading=L, par_gap=G)[1]
                for p, cx, mw, t, b, a, m, r in specs)
        if best is None or u > best[0]:
            best = (u, L, G)
        if u >= base_size:
            break
    u, L, G = best; items = []
    for p, cx, mw, t, b, a, m, r in specs:
        its, _ = eng.layout_block(p, cx, mw, t, b, a, m, base_size=u, min_size=min_size, leading=L, par_gap=G)
        for it in its: it['role'] = r
        items += its
    return items, u


# ---------------------------------------------------------------- 版型（依實際卡片改寫）
# 範例 A：「卡名＋上方說明＋幾個結果格」（每格各自置中，同版型的所有結果格統一字級）
def geo_sections(key, lay):
    secs = regs(lay, 2)
    return [(pars, s['cx'], (s['zx1'] - s['zx0']) - 60, s['top'] + 10, s['bottom'] - 8, (s['top'] + s['bottom']) / 2)
            for s, pars in zip(secs, C[key]['sections'])]


def fit_sections():
    """第一輪：每格放得下的最大字級 → 所有同版型卡片取最小值"""
    fits = [block(*g, 'centre', 'sec')[1] for key, lay in L.items() if lay['type'] == 'sections' for g in geo_sections(key, lay)]
    return min(fits) if fits else 32


U_SEC = fit_sections()


def layout_sections(key, lay):
    cc = C[key]; items = []; rep = {}
    t = union(regs(lay, 0))
    items.append(single(cc['title'], 'title', (t['zx0'] + t['zx1']) / 2, (t['by0'] + t['by1']) / 2, t['zx1'] - t['zx0'] - 40, 'title', (t['top'], t['bottom'])))
    if cc.get('top'):
        r1 = union(regs(lay, 1))
        its, rep['top'] = block(cc['top'], r1['cx'], r1['zx1'] - r1['zx0'] - 40, r1['top'] + 6, r1['bottom'] - 6, (r1['by0'] + r1['by1']) / 2, 'centre', 'top')
        items += its
    rep['sec'] = []
    for g in geo_sections(key, lay):
        its, sz = block(*g, 'centre', 'sec', base_size=U_SEC); items += its; rep['sec'].append(sz)
    return items, rep


# 範例 B：「卡名＋內文（從上方開始排）＋標籤列＋名稱列＋小框＋按鈕」
def layout_body(key, lay):
    cc = C[key]; items = []; rep = {}
    t = union(regs(lay, 0))
    items.append(single(cc['title'], 'title', (t['zx0'] + t['zx1']) / 2, (t['top'] + t['bottom']) / 2, t['zx1'] - t['zx0'] - 40, 'title', (t['top'], t['bottom'])))
    b = union(regs(lay, 1))
    its, rep['body'] = block(cc['body'], (b['zx0'] + b['zx1']) / 2, b['zx1'] - b['zx0'] - 60, b['top'] + 8, b['bottom'] - 14, b['by0'] - 4, 'top', 'body')
    items += its
    if cc.get('tag'):
        tb = union(regs(lay, 2)); items.append(single(cc['tag'], 'tag', tb['cx'], (tb['by0'] + tb['by1']) / 2, tb['zx1'] - tb['zx0'] - 20, 'tag'))
    if cc.get('name'):
        nb = union(regs(lay, 3)); items.append(single(cc['name'], 'name', nb['cx'], (nb['by0'] + nb['by1']) / 2, nb['zx1'] - nb['zx0'] - 40, 'name', (nb['top'], nb['bottom'])))
    if cc.get('box'):
        cb = union(regs(lay, 4))
        its, rep['box'] = block(cc['box'], (cb['zx0'] + cb['zx1']) / 2, cb['zx1'] - cb['zx0'] - 40, cb['top'] + 6, cb['bottom'] - 6, (cb['top'] + cb['bottom']) / 2, 'centre', 'box')
        items += its
    if cc.get('button'):
        sb = union(regs(lay, 5)); items.append(single(cc['button'], 'btn', sb['cx'], (sb['by0'] + sb['by1']) / 2, sb['zx1'] - sb['zx0'] - 20, 'button'))
    return items, rep


LAYOUTS = {'sections': layout_sections, 'body': layout_body}     # layout.json 的 type → 排字函式

# ---------------------------------------------------------------- 產生 plan
plan, sizes = {}, {}
for key, lay in L.items():
    if ONLY and key not in ONLY: continue
    items, rep = LAYOUTS[lay['type']](key, lay)
    plan[key] = dict(page=lay.get('page', 1), name=C[key].get('title', key), origin=lay['origin'], size=lay['size'],
                     rotated=lay.get('rotated', False), items=items)
    sizes[key] = rep

# 對比檢查：背景取去英文後的底圖（卡片內座標；倒轉半邊先轉正）
_fc = {}; _pages = {}


def font_fn(w, s):
    if (w, s) not in _fc: _fc[(w, s)] = load_font(w, s)
    return _fc[(w, s)]


def icon_w(s):
    return ICON.get(s.get('id'), {}).get('w', 30)


def bg_lookup(key, pc, it, x0, y0, x1, y1):
    p = pc['page']
    if p not in _pages:
        _pages[p] = cv2.imdecode(np.fromfile(os.path.join(WD, BASE_PATTERN.format(p=p)), np.uint8), cv2.IMREAD_COLOR)
    ox, oy = pc['origin']; W, H = pc['size']
    im = _pages[p][oy:oy + H, ox:ox + W]
    if pc.get('rotated'): im = cv2.rotate(im, cv2.ROTATE_180)
    a0, a1 = int(max(0, x0 - 4)), int(min(W, x1 + 4)); b0, b1 = int(max(0, y0 - 2)), int(min(H, y1 + 2))
    reg = im[b0:b1, a0:a1].reshape(-1, 3)[:, ::-1]
    return np.median(reg, axis=0) if len(reg) else np.array([255, 255, 255])


rep = contrast_pass(plan, bg_lookup, font_fn, icon_w, allow_flip=False)
n_ic = icon_sharpen.run(plan, os.path.join(WD, 'zh', 'icons'), ICON)   # 圖示放大後銳化、校正不透明度 → zh/icons/sized/，plan 改指向它
if n_ic: print('圖示銳化', n_ic, '個')
out = os.path.join(WD, 'zh', 'plan_v1.json')
if ONLY and os.path.exists(out):
    old = json.load(open(out, encoding='utf-8')); old.update(plan); plan = old
json.dump(plan, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
if rep:
    print('對比 最低：調整前', min(r[3] for r in rep), '調整後', min(r[4] for r in rep))
    print('  最低幾段:', sorted(rep, key=lambda r: r[4])[:5])
for k, v in sizes.items(): print(' ', k, C[k].get('title', ''), v)
