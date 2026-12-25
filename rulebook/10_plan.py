# -*- coding: utf-8 -*-
# 規則書排字 plan v2（規則說明見 references/rulebook.md「排版」）：
#  1) 圖示：譯文 {ic_XXXX} → 由 PDF 內嵌圖示字型渲染的透明 PNG（顏色取原圖該段圖示、大小隨字級）
#  2) 字級：每頁內文統一放大倍率 k（同欄段落串接共用空間，上限 kmax）；小標題照原書和內文的比例放大、
#     章節大標題不可比較小的標題小；圖說、附註、並排標籤、配件清單、引言也跟著放大，但不碰圖、不碰其他段落
#  3) 範圍：blocks_v2（PDF 逐字範圍）；段落下緣保留原段距；插圖自動偵測＋book.json obstacles
# usage: py 10_plan.py [scan] [頁碼…]   scan＝只列出每頁放大倍率；給頁碼時只排那幾頁（可分組平行跑，各存 plan_v2_<頁碼>.json 再合併）
# 每本書的設定（內文字級、KEEP、圖說、放大上限、邊框寬、圖片圖示、字色代號…）都在 book.json。
import json, re, sys, os
import numpy as np, cv2
import pymupdf as fitz
from book import CFG as _CFG
SUBHEAD_CHAIN = _CFG.get('subhead_chain', True)
BODY_LEADING = _CFG.get('body_leading', 1.32)                          # 內文行距（原書很密、行距 1.2 時可設 1.25：同樣空間放得下大一點的字）
from book import (W, S, PDF, GLOSSARY, BODY_PT, KEEP, CAPTIONS, BODY_EXTRA, UNIFORM, KMAX, SIDE_FRAME, IMAGE_ICONS,
                  COLOUR_TAGS, MARKER_COLOUR, RELATED_PREFIX, OBSTACLES, is_icon_font)
from zh_engine import Engine, load_font
from readability import contrast_pass
from PIL import Image, ImageDraw, ImageFont
B = json.load(open(W('blocks_v2.json'), encoding='utf-8'))
ZH = json.load(open(W('zh_v2.json'), encoding='utf-8'))
LAB = json.load(open(W('label_v2.json'), encoding='utf-8')) if os.path.exists(W('label_v2.json')) else {}          # v2：並排／多行標籤（PDF 精確位置）
DOC = fitz.open(PDF)
OPEN = '(「『〔（《〈'; CLOSE = ')」』〕），。、：；！？…—》〉'   # 書名號（2026-12-23）
_GL = json.load(open(GLOSSARY, encoding='utf-8'))['terms'] if GLOSSARY else []
NAMES = sorted({t['zh'] for t in _GL if '‧' in t['zh']}, key=len, reverse=True)   # 含「‧」的人名不可拆開換行
NAME_RE = '|'.join(re.escape(n) for n in NAMES) + '|' if NAMES else ''
from zh_breaks import COMMON_WORDS                                     # 詞清單：中文詞不從中間斷行（「服務標記」不會斷成「服／務標記」）
_GLW = {w.strip() for t in _GL if t.get('zh') for w in re.split(r'[／/（）()、，]', t['zh'])}   # 「第一時代／第二時代」拆成個別的詞
_GLW |= {w[:-2] for w in _GLW if w.endswith(('標記', '卡')) and len(w) >= 4} | {w[:-1] for w in _GLW if w.endswith('卡') and len(w) >= 3}   # 「溯時延續標記」也收「溯時延續」
_WORDS = sorted({w for w in set(COMMON_WORDS) | _GLW
                 if len(w) >= 2 and '‧' not in w and not re.fullmatch(r'[A-Za-z0-9 \-\'’.,?!/「」]+', w)},
                key=len, reverse=True)
WORD_RE = '|'.join(re.escape(w) for w in _WORDS) + '|' if _WORDS else ''
MEASURE = '點張個位件次格片顆票'
def brk(s):
    toks = re.findall(NAME_RE + r'⦅[^⦆]*⦆|\[/?[bih]\]|\[c=#[0-9a-fA-F]{6}\]|\[/c\]|\{[\w\-#]+\}|〔[^〕]*〕|[A-Za-z0-9#@&\'’\-.,/+×]+(?: [A-Za-z0-9#@&\'’\-.,/+×]+)*|\s+|' + WORD_RE + '.', s)
    units = []
    for t in toks:
        if re.fullmatch(r'(?:\[/?[bih]\]|\[c=#[0-9a-fA-F]{6}\]|\[/c\])', t): units.append(t); continue
        if len(t) > 24 and ' ' in t:                                   # 長串英文（人名清單）：可在空格處換行
            ws = t.split(' ')
            for i_, w_ in enumerate(ws):
                units.append(w_ + (' ' if i_ < len(ws) - 1 else ''))
            continue
        if units and (t.isspace() or t in MEASURE and re.search(r'\d\s*$', units[-1] or '')):   # 空格、數字＋量詞（18 個）不拆開
            units[-1] += t; continue
        if units and (t[0] in CLOSE or (units[-1] and units[-1][-1] in OPEN) or re.fullmatch(r'(?:\[/?[bih]\]|\[c=#[0-9a-fA-F]{6}\]|\[/c\])', units[-1] or '')):
            units[-1] += t
        else: units.append(t)
    out = '|'.join(units).replace('⦅', '').replace('⦆', '')          # ⦅…⦆：不可斷開的詞（圖說等）
    out = re.sub(r'\|(\[/[bihc]\])', r'\1', out); out = re.sub(r'(\[[bih]\]|\[c=#[0-9a-fA-F]{6}\])\|', r'\1', out)
    return out
pages = {}
def page(kind, p):
    k = (kind, p)
    if k not in pages:
        pages[k] = cv2.imdecode(np.fromfile(W('pages_orig', f'page_{p}.png') if kind == 'o' else W('pages_rm2', f'page_{p}.png'), np.uint8), cv2.IMREAD_COLOR)
    return pages[k]
BGC = {}
def gray_bg(p):
    if p not in BGC:
        g = page('o', p).astype(np.int16).mean(axis=2)
        BGC[p] = (g, cv2.medianBlur(g.astype(np.uint8), 41).astype(np.int16))
    return BGC[p]
import functools
obst = {}
def obstacle(p):
    if p not in obst:
        g = cv2.cvtColor(page('b', p), cv2.COLOR_BGR2GRAY).astype(np.int16)
        bg = cv2.medianBlur(g.astype(np.uint8), 41).astype(np.int16)
        m = (np.abs(g - bg) > 45).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats(m, connectivity=8)   # 星空、紙紋上零星的小亮點／小斑點不算障礙物（只留插圖、框線這類大圖形）
        small = (st_[:, 4] < 120) & (st_[:, 2] < 25) & (st_[:, 3] < 25); small[0] = False
        m[small[lab_]] = 0
        obst[p] = m
        for c in B[str(p)]:                                              # 圖說：英文清掉後底圖上看不到，排內文時要避開原圖說範圍
            if c['id'] in CAPTIONS:
                x0, y0, x1, y1 = c['bbox']; obst[p][max(0, y0 - 12):y1 + 12, max(0, x0 - 12):x1 + 12] = 1
        for (x0, y0, x1, y1) in OBSTACLES.get(p, []):                   # book.json 手動標的插圖範圍：整塊當障礙物
            obst[p][max(0, int(y0)):int(y1), max(0, int(x0)):int(x1)] = 1
    return obst[p]
CC = {}
def text_colour(p, b):
    if b['id'] in CC: return CC[b['id']]
    CC[b['id']] = _text_colour(p, b); return CC[b['id']]
def _text_colour(p, b):
    O = page('o', p).astype(np.int16); g, bg = gray_bg(p)
    cols = []
    bl_ = B[str(p)]; ids_ = [c['id'] for c in bl_]; lines_ = list(b['lines'])
    for c in bl_[ids_.index(b['id']) + 1:]:                              # 併入本段的續行也一起量（第一行常只抓到彩色的條列符號）
        if c['id'] in MERGED: lines_ += c['lines']
        else: break
    for (x0, y0, x1, y1) in lines_:
        sub = O[y0:y1, x0:x1]; d = np.abs(g[y0:y1, x0:x1] - bg[y0:y1, x0:x1]) > 60
        if d.any(): cols.append(sub[d].reshape(-1, 3))
    if not cols: return '#202020'
    cinfo = COLINFO.get(b['id'])
    if cinfo and cinfo.get('mixed') and cinfo.get('main') in ('k', 'r', 'u'):   # 混色段落（黑字夾紅字／藍字）：整段中位數會混成褐色、灰藍色
        ref = main_ref(p, cinfo['main'])                                           # → 改用同頁（或全書）同主色單色段落的量測值，和相鄰段落一致
        if ref: return ref
    c = np.median(np.vstack(cols), axis=0)[::-1]
    return '#%02x%02x%02x' % tuple(int(v) for v in c)
MREF = {}
def main_ref(p, main):
    """同頁同主色的單色段落字色中位數；該頁沒有就用全書"""
    key = (p, main)
    if key not in MREF:
        def meas(pp):
            out = []
            for c in B[str(pp)]:
                ci = COLINFO.get(c['id'])
                if ci and ci.get('main') == main and not ci.get('mixed') and not c['heading'] and c['id'] not in KEEP:
                    h = _text_colour(pp, c); out.append([int(h[i:i + 2], 16) for i in (1, 3, 5)])
            return out
        v = meas(p)
        if not v:
            if ('all', main) not in MREF:
                allv = [x for pp in B for x in meas(int(pp))]
                MREF[('all', main)] = '#%02x%02x%02x' % tuple(int(x) for x in np.median(allv, axis=0)) if allv else None
            MREF[key] = MREF[('all', main)]
        else:
            MREF[key] = '#%02x%02x%02x' % tuple(int(x) for x in np.median(v, axis=0))
    return MREF[key]
COLINFO = json.load(open(W('colors.json'), encoding='utf-8')) if os.path.exists(W('colors.json')) else {}   # 03b_annotate.py 產生：每段主色與是否混色

IC = {}
def icon_colour(p, b, fallback):
    if b['id'] not in IC: IC[b['id']] = _icon_colour(p, b, fallback)
    return IC[b['id']]
def _icon_colour(p, b, fallback):
    """原圖該段圖示的顏色（PDF 圖示字元外框內、與背景差異大的像素中位數）"""
    O = page('o', p); g, bg = gray_bg(p)
    x0, y0, x1, y1 = b['bbox']; px = []
    for blk in DOC[p - 1].get_text('rawdict', clip=fitz.Rect(x0 / S - 2, y0 / S - 2, x1 / S + 2, y1 / S + 2))['blocks']:
        for l in blk.get('lines', []):
            for sp in l['spans']:
                if not is_icon_font(sp['font']): continue
                for c in sp['chars']:
                    a, bb, cc, dd = [int(round(v * S)) for v in c['bbox']]
                    d = np.abs(g[bb:dd, a:cc] - bg[bb:dd, a:cc]) > 60
                    if d.any(): px.append(O[bb:dd, a:cc][d])
    if not px: return fallback
    c = np.median(np.vstack(px), axis=0)[::-1]
    return '#%02x%02x%02x' % tuple(int(v) for v in c)
# ---------- 圖示 PNG ----------
IFONT = ImageFont.truetype(W('iconfont', 'icons_fixed.ttf'), 400) if os.path.exists(W('iconfont', 'icons_fixed.ttf')) else None
os.makedirs(W('icons2'), exist_ok=True)
ICON = {k: dict(v) for k, v in IMAGE_ICONS.items()}            # 句中的圖片圖示（不是圖示字型；從原圖剪下放 icons2/）
def make_icon(gid, col, size):
    h = max(12, round(size * 0.92)); iid = 'ic_%s_%s_%d' % (gid, col.lstrip('#'), h)
    if iid in ICON: return iid
    if IFONT is None: raise SystemExit('譯文有 {ic_…} 圖示，但還沒做圖示字型：先跑 07_icon_font.py')
    im = Image.new('L', (700, 600), 0); ImageDraw.Draw(im).text((50, 50), chr(int(gid, 16)), font=IFONT, fill=255)
    bb = im.getbbox(); a = im.crop(bb)
    w = max(1, round(a.width * h / a.height)); a = a.resize((w, h), Image.LANCZOS)
    rgb = tuple(int(col[i:i + 2], 16) for i in (1, 3, 5))
    out = Image.new('RGBA', (w, h), rgb + (0,)); out.putalpha(a)
    fn = iid + '.png'; out.save(W('icons2', fn))
    ICON[iid] = dict(file=fn, w=w, h=h, fixed=True); return iid             # 已依字級渲染（和中文字一樣高），引擎不再縮放
COLMAP = COLOUR_TAGS                                                   # 譯文 [r][u][k] → [c=#…]（book.json 的 colour_tags）
MARK_COL = MARKER_COLOUR                                               # 段首的條列符號、編號一律用這個顏色（None＝不改）
def colourize(z):
    z = re.sub(r'\[([ruk])\]', lambda m: '[c=' + COLMAP[m.group(1)] + ']', z); z = re.sub(r'\[/[ruk]\]', '[/c]', z)
    if not MARK_COL: return z
    return re.sub(r'^((?:\[b\])?\s*)(•|·|\d{1,2}\.|[a-z]\.)(?=\s)', lambda m: m.group(1) + '[c=' + MARK_COL + ']' + m.group(2) + '[/c]', z)
def with_icons(z, col, size):
    z = colourize(z)
    return re.sub(r'\{ic_(\w+?)\}', lambda m: '{' + make_icon(m.group(1), col, size) + '}', z)
# ---------- 段落排版 ----------
WR = {}
def wraps(b, p=None):
    """繞圖排：較短的行右側（到最長行的右端）確實有插圖；一般靠左段落的參差行尾不算"""
    if b['id'] in WR: return WR[b['id']]
    p = p or int(b['id'].split('-')[0]); L = b['lines']; r = False
    if len(L) >= 2:
        xr = max(l[2] for l in L)
        for (x0, y0, x1, y1) in L:
            if xr - x1 < 40: continue
            ob = obstacle(p)[y0:y1, x1 + 12:xr]
            if ob.size and ob.sum() > 0.02 * ob.size: r = True; break
    WR[b['id']] = r; return r
import glob as _glob
MERGED = {k for f in _glob.glob(W('zh_[a-z].json')) for k, v in json.load(open(f, encoding='utf-8')).items() if v == ''}   # 譯文空字串＝併入前一段（zh_v2.json 不含這些段落）
for _p, _bl in B.items():
    for _i in range(1, len(_bl)):
        _b, _a = _bl[_i], _bl[_i - 1]; _z = ZH.get(_b['id'], '')
        if re.match(r'(?:\[i\])?——', _z) and ZH.get(_a['id']) and -5 <= _b['bbox'][1] - _a['bbox'][3] < 1.5 * _b['size'] * S:
            ZH[_a['id']] = ZH[_a['id']] + _z; del ZH[_b['id']]; MERGED.add(_b['id'])   # 引言的人名（「——韓‧索羅」）另成一段：併入引言一起排，字級才會一致
    _hs = [b for b in _bl if b['heading']]
    for b in _hs:                                                              # 同一欄、同字級的標題左緣都對齊、寬度不同 → 是靠左的標題（原文填滿外框時會被判成置中）
        same = [c for c in _hs if c is not b and abs(c['size'] - b['size']) < 0.3 and abs(c['bbox'][0] - b['bbox'][0]) <= 6
                and abs((c['bbox'][2] - c['bbox'][0]) - (b['bbox'][2] - b['bbox'][0])) > 20]
        if same and b['align'] == 'center': b['align'] = 'left'
    for _i, b in enumerate(_bl):                                               # 併入續行的段落：寬度用整段（含續行）的範圍；各行中心對齊＝置中的段落（卡牌旁的說明框：
        fl = []                                                                # 第一行粗體名稱另成一段時，只看第一行會被判成靠左、寬度只剩名稱那麼寬，中文被擠成小字）
        for c in _bl[_i + 1:]:
            if c['id'] in MERGED: fl.append(c)
            else: break
        if not fl: continue
        L_ = b['lines'] + [l for c in fl for l in c['lines']]
        b['ubbox'] = [min(l[0] for l in L_), b['bbox'][1], max(l[2] for l in L_), max(l[3] for l in L_)]
        xs0 = [l[0] for l in L_]; cs = [(l[0] + l[2]) / 2 for l in L_]
        if (b['align'] == 'left' and not b['heading'] and not re.match(r'(?:\[c=#[0-9a-fA-F]{6}\])?(?:\[b\])?\s*(?:•|·|♦|\d+\.|[a-z]\.)', ZH.get(b['id'], ''))
                and max(xs0) - min(xs0) > 25 and np.std(cs) < 10):
            b['align'] = 'center'
def eff_y1(b, blocks):
    """段落下緣（含併入本段的續行）"""
    ids_ = [c['id'] for c in blocks]; y1 = b['bbox'][3]
    for c in blocks[ids_.index(b['id']) + 1:]:
        if c['id'] in MERGED: y1 = max(y1, c['bbox'][3])
        else: break
    return y1
def merged_lines(b, blocks):
    """譯文是空字串、併入本段的後續段落行數"""
    ids_ = [c['id'] for c in blocks]; n = 0
    for c in blocks[ids_.index(b['id']) + 1:]:
        if c['id'] in MERGED: n += len(c['lines'])
        else: break
    return n
obst_b = {}
def obstacle_body(p):
    """內文繞圖排用：插圖＋圖說、附註、並排標籤（比內文小的段落；英文清掉後底圖上看不到，內文會排進去）"""
    if p not in obst_b:
        m = obstacle(p).copy()
        for c in B[str(p)]:
            if c['heading'] or not ZH.get(c['id']) or c['id'] in KEEP: continue
            if c['size'] < BODY_PT - 0.5 or c['id'] in LAB:
                x0, y0, x1, y1 = c['bbox']; m[max(0, y0 - 12):y1 + 12, max(0, x0 - 12):x1 + 12] = 1
        obst_b[p] = m
    return obst_b[p]
def rect_clear(p, b, blocks, rects, ob_frac=0.002):
    """放大後的文字範圍：不可碰到插圖、其他段落（原範圍）"""
    for a in rects:
        ob = obstacle(p)[max(0, int(a[1]) - 6):int(a[3]) + 6, max(0, int(a[0]) - 8):int(a[2]) + 8]
        if ob.size and ob.sum() > ob_frac * ob.size: return False
        for c in blocks:
            if c is b or not (ZH.get(c['id']) or c['id'] in KEEP): continue
            q = c['bbox']
            if min(q[3], a[3]) > max(q[1], a[1]) and min(q[2], a[2]) > max(q[0], a[0]): return False
    return True
def item_rects(items):
    e_ = Engine(styles=dict(rule=dict(weight='Regular', size=30, color='#000000')), icons=ICON); out = []
    for it in items:
        s_ = seg_size(it); w = e_.width_of(it['segs'])
        xl = it.get('x0', it['cx'] - w / 2); out.append([xl, it['cy'] - 0.5 * s_, xl + w, it['cy'] + 0.5 * s_])
    return out
def free_w(p, x0, xmax, ya, yb):
    """x0 往右到第一個插圖／框線之前的可用寬度（只看 ya..yb 這幾列）"""
    ob = obstacle_body(p)[max(0, int(ya)):int(yb), int(x0):int(xmax)]
    if not ob.size: return xmax - x0
    cols = np.nonzero(ob.sum(axis=0) > 2)[0]
    return int(cols[0]) - 30 if len(cols) else xmax - x0
COLR = {}
def col_right(p, b, blocks):
    """同一欄（左緣相近的內文段落）最右的右緣＝這一欄可用的寬度上限"""
    if b['id'] not in COLR:
        x0 = b['bbox'][0]
        starts = [d['bbox'][0] for d in blocks if not d['heading'] and d['bbox'][0] > x0 + 200]   # 右邊其他欄的起點
        def spans_cols(c):                                                  # 橫跨到右邊其他欄的段落（例：頁首跨欄的簡介）不代表這一欄的寬度
            return any(c['bbox'][0] + 200 < s0 < c['bbox'][2] - 100 for s0 in starts)
        COLR[b['id']] = max([c['bbox'][2] for c in blocks if abs(c['bbox'][0] - x0) <= 80 and not c['heading'] and abs(c['size'] - b['size']) < 0.3
                             and (c is b or not spans_cols(c))] + [b['bbox'][2]])
    return COLR[b['id']]
def head_col_right(b, blocks):
    """標題所在欄的右緣：左緣相近的非標題段落最右端（不含橫跨到右邊其他欄的段落）"""
    x0 = b['bbox'][0]
    starts = [d['bbox'][0] for d in blocks if not d['heading'] and d['bbox'][0] > x0 + 200]
    nx = min(starts) if starts else None
    return max([c['bbox'][2] for c in blocks if not c['heading'] and abs(c['bbox'][0] - x0) <= 80 and (nx is None or c['bbox'][2] < nx)] + [b['bbox'][2]])
def heading_right(p, b, blocks):
    """標題可用到的右緣：標題正下方（4 個標題高度內、左緣相近）的段落最右端；同一列右邊有其他段落時停在它前面 30px。
    （舊做法 head_col_right 會被頁面下方別欄、範例框裡的段落誤判成「下一欄」，標題被限制在英文原寬，
      「拜訪村民（Visit a Villager）」這類較長的中文標題被縮得比同頁其他標題小）"""
    x0, y0, x1, y1 = b['bbox']; h = y1 - y0
    below = [c for c in blocks if c is not b and not c['heading'] and c['id'] not in KEEP and ZH.get(c['id'])
             and abs(c['bbox'][0] - x0) <= 80 and y1 - 5 <= c['bbox'][1] < y1 + 4 * h]
    R = max([c.get('ubbox', c['bbox'])[2] for c in below] + [x1])
    for c in blocks:
        if c is b or not (ZH.get(c['id']) or c['id'] in KEEP): continue
        q = c['bbox']
        if min(q[3], y1) - max(q[1], y0) > 0 and q[0] > x1 - 5: R = min(R, q[0] - 30)
    return max(R, x1)
def cap_span(p, b, blocks):
    """圖說、附註可用的左右範圍：從原範圍往左右延伸，到插圖、其他段落前 30px 為止（最多各 400px）"""
    x0, y0, x1, y1 = b['bbox']; ob = obstacle(p)[int(y0):int(y1), :]
    W_ = ob.shape[1]; cols = ob.sum(axis=0) > 0
    L = x0
    while L > max(0, x0 - 400) and not cols[L - 1]: L -= 1
    R = x1
    while R < min(W_ - 1, x1 + 400) and not cols[R]: R += 1
    for c in blocks:
        if c is b or not (ZH.get(c['id']) or c['id'] in KEEP or c['id'] in MERGED): continue   # 併入前一段的續行也算（2026-12-23 深淵之中第 10 頁：右欄「預知」的續行被略過，左欄 9pt 段落伸進右欄）
        q = c['bbox']
        if min(q[3], y1 + 10) - max(q[1], y0 - 10) <= 0: continue
        if q[2] <= x0: L = max(L, q[2])
        elif q[0] >= x1: R = min(R, q[0])
    pl_ = min(c['bbox'][0] for c in blocks); pr_ = max(c['bbox'][2] for c in blocks)   # 不超出這一頁文字的左右邊界（頁面邊框偵測不一定抓得到）
    return min(x0, max(L + 30, pl_)), max(x1, min(R - 30, pr_))
def is_subhead(b):
    """段落小標題：不是標題字型、單行、靠左、比內文大一點（≤1.3 倍）的粗體字（「Token Limits」「Cubes (Monarch Power…)」）。
    舊版不參與串接，固定在原位置：一欄被好幾個小標題切成小段，每段只能用自己原本的高度，中文行距放大後差一行就整段縮字
    （EUPoP 第 2 頁右欄 1.0～1.04 倍、左欄 1.2 倍）。book.json subhead_chain=false 可關掉。"""
    return SUBHEAD_CHAIN and not b['heading'] and b['align'] == 'left' and len(b['lines']) == 1 and b['id'] not in LAB \
        and BODY_PT + 0.5 <= b['size'] <= 1.3 * BODY_PT and b['en'].lstrip().startswith('**')
def is_body(b, zh):
    """內文＝原文 10pt（一般段落、條列、引言）；9pt 的圖說、標籤、製作名單維持原比例"""
    return not b['heading'] and b['id'] not in LAB and (abs(b['size'] - BODY_PT) < 0.3 or b['id'] in BODY_EXTRA)
LC = {}
def limits(p, b, blocks):
    if b['id'] not in LC: LC[b['id']] = _limits(p, b, blocks)
    return LC[b['id']]
def _limits(p, b, blocks):
    x0, y0, x1, y1 = b['bbox']; size_px = b['size'] * S
    if b['align'] == 'left' and not b['heading'] and is_body(b, ZH.get(b['id'], '')):   # 中文會排到整欄寬：下方的圖要看到欄右緣（英文行較短時，右邊較高的圖會被漏掉）
        x1 = max(x1, col_right(p, b, blocks))
    below = [c['bbox'][1] for c in blocks if c is not b and c['bbox'][1] > y0 + 5 and min(c['bbox'][2], x1) - max(c['bbox'][0], x0) > 20
             and (ZH.get(c['id']) or c['id'] in KEEP)]
    H = page('o', p).shape[0]
    bot = (min(below) - max(6, min(0.8 * (min(below) - y1), 0.45 * size_px))) if below else H - 60   # 保留原段距的大部分（放大後段落不可貼住下一段）
    ob = obstacle(p)[int(y1) + 4:int(bot), int(x0):int(x1)]          # 原段落下方：插圖、框線
    if ob.size:
        rows = np.nonzero(ob.sum(axis=1) > max(4, 0.01 * (x1 - x0)))[0]
        if len(rows): bot = min(bot, int(y1) + 4 + int(rows[0]) - 16)   # 與插圖／標題框保留間距
    tb = tint_box(p, b, blocks) if b['id'] in TINTED else None
    if tb: bot = min(bot, tb[1] - 0.3 * size_px)                         # 被色塊切開的條列裡、在色塊上的段落：不超出色塊下緣（其他段落不受影響：圖上的標籤也常落在單色區塊上）
    return max(bot, y1 + 2)
def shape_wrap(p, eng, z, x0, xlim, y0, size, ind, leading=None):
    leading = leading or BODY_LEADING
    """繞圖排：逐行量右側的插圖，每行的可用寬度＝到插圖前 30px。插圖旁的行短、插圖下方恢復全寬（原書文字繞著插圖排的版面）。
    回傳 items（靠左，含 x0）；ind＝第二行起的懸掛縮排。"""
    qc = eng.ST.get('quote_color')
    chunks = eng.tokens(brk(z), 'rule', size)
    lh = round(size * leading); full = xlim - x0
    def avail(y, first):
        off = 0 if first else ind
        a = free_w(p, x0 + off, xlim + 4, y, y + size)
        if a < 0.25 * full: a = full - off                                  # 太窄：多半是誤判（緊貼的框線），照全寬
        return min(a, full - off)
    out, cur, w, y, first = [], [], 0.0, y0, True
    a = avail(y, True)
    for c in chunks:
        if cur and w + c['w'] > a:
            out.append((cur, y, first)); y += lh; first = False; cur, w = [], 0.0; a = avail(y, False)
        cur.append(c); w += c['w']
    if cur: out.append((cur, y, first))
    items = []
    for l, yy, f in out:
        segs = eng.line_segs(l, qc); xs = x0 + (0 if f else ind)
        items.append(dict(cx=xs + eng.width_of(segs) / 2, cy=yy + size / 2, segs=segs, x0=xs))
    return items
def layout(p, b, blocks, k, top=None, bot_override=None, shrink=True, idelta=2):
    zh = ZH[b['id']]; x0, y0, x1, y1 = b['bbox']; size_px = b['size'] * S; heading = b['heading']
    if 'ubbox' in b: x0, x1 = b['ubbox'][0], b['ubbox'][2]                  # 含併入的續行（說明框第一行是粗體名稱時，寬度要看整段）
    if RELATED_PREFIX and zh.startswith(RELATED_PREFIX):                    # 相關主題：每個主題不可拆開，只在「、」處換行
        head_, rest_ = zh[len(RELATED_PREFIX):], None
        zh = RELATED_PREFIX + '、'.join('⦅' + t + '⦆' for t in head_.split('、'))
    base = round(size_px * (0.86 if heading else 0.92) * k)
    col = text_colour(p, b); icol = icon_colour(p, b, col) if '{ic_' in zh else col
    st = dict(rule=dict(weight='Bold' if heading else 'Regular', size=base, color=col),
              label=dict(weight='Bold', size=base, color=col), head=dict(weight='Bold', size=base, color=col), quote_color=col)
    bot = limits(p, b, blocks) if bot_override is None else bot_override
    if top is not None: y0 = top
    nl = len(b['lines']); maxw = max(x1 - x0, 60)
    nlm = nl + merged_lines(b, blocks)                                  # 含併入本段的後續行（引言的人名行）
    ralign = None
    if nlm == 1 and not heading and b['id'] not in LAB and not re.match(r'(?:\[c=#[0-9a-fA-F]{6}\])?(?:\[b\])?\s*(?:•|·|\d+\.|[a-z]\.)', zh):   # 一行、貼齊欄右緣、左邊空出來的段落（引言＋人名）：可往左用到整欄寬，靠右對齊
        # 條列、編號項目不算（2026-12-24 Long Live the King 第 19 頁：「3. …」原文剛好排滿到欄右緣，被當成引言靠右）
        cl = [c['bbox'][0] for c in blocks if c is not b and not c['heading'] and abs(c['bbox'][2] - x1) <= 80 and c['bbox'][0] < x0 - 60
              and min(c['bbox'][3], y1 + 300) - max(c['bbox'][1], y0 - 300) > 0]
        if cl and abs(head_col_right(b, blocks) - x1) <= 30:
            ralign = x1; x0 = max(min(cl), x0 - 2000); maxw = x1 - x0
    calign = None
    listed = re.match(r'(?:\[c=#[0-9a-fA-F]{6}\])?(?:\[b\])?\s*(?:•|·|\d+\.|[a-z]\.)', zh) or any(   # 條列項目、左緣和上下段落對齊的不算
        c is not b and abs(c['bbox'][0] - x0) <= 10 and abs(c['bbox'][1] - y0) < 4 * size_px for c in blocks)
    if nlm == 1 and not heading and ralign is None and b['id'] not in LAB and not listed:   # 一行、置中、左右空著的段落（標題下的引言、圖說）：可往兩邊對稱延伸，仍置中
        L_, R_ = cap_span(p, b, blocks); cx_ = (x0 + x1) / 2
        if L_ < x0 - 100 and R_ > x1 + 100 and abs(cx_ - (L_ + R_) / 2) < 60:
            half = min(cx_ - L_, R_ - cx_); x0, x1 = cx_ - half, cx_ + half; maxw = x1 - x0; calign = cx_
    capm = not heading and b['id'] not in LAB and not is_body(b, zh)      # 圖說、附註：可用到左右沒有圖、沒有其他段落的空間（最多原寬 1.7 倍）
    if capm:
        L_, R_ = cap_span(p, b, blocks)
        if b['align'] == 'left': maxw = max(maxw, min(R_ - x0, 1.7 * (x1 - x0)))
        else: maxw = max(maxw, min(2 * min((x0 + x1) / 2 - L_, R_ - (x0 + x1) / 2), 1.7 * (x1 - x0)))
    if nl >= 3 and wraps(b, p) and b['align'] != 'left': maxw = max(min(l[2] - x0 for l in b['lines'][:-1]), 60)
    plain = re.sub(r'(?:\[/?[bih]\]|\[c=#[0-9a-fA-F]{6}\]|\[/c\])|\{[^}]*\}', '', zh)
    if nl == 1 and (heading or len(plain) <= 12):
        maxw = max(maxw, int(base * len(plain) * 1.08))
    elif nlm == 1 and listed and not heading and b['id'] not in LAB and is_body(b, zh):
        # 一行的條列短項目（配件清單），中文含英文名而超過 12 字：右邊空著就可用到空白處（cap_span），不必縮成小字
        # （2026-12-23 深淵之中 3-29「1 張果醬罐手榴彈 (JAM TIN GRENADE) 物品卡」被鎖在原文寬度，縮到 30px，同列其他項目 49px）
        L_, R_ = cap_span(p, b, blocks)
        maxw = max(maxw, min(R_ - x0, int(base * len(plain) * 1.08)))
        if heading and b['align'] == 'left': maxw = min(maxw, max(heading_right(p, b, blocks) - x0, x1 - x0))   # 標題放大後不可超出這一欄
    if heading and k > 1.0 and b['align'] == 'left':                  # 放大的小標題可用到整欄寬（原文兩行、中文一行放得下），但要避開右側插圖
        maxw = max(maxw, heading_right(p, b, blocks) - x0)
        fw_ = free_w(p, x0, x0 + maxw + 4, y0, y1)
        if fw_ >= 0.4 * maxw: maxw = min(maxw, max(fw_, x1 - x0))
    m_ = re.match(r'(?:\[c=#[0-9a-fA-F]{6}\])?(\[b\])?\s*(•|·|\d+\.|[a-z]\.)\s*', zh)                 # 條列：第二行起懸掛縮排
    ind = 0
    if m_:
        L = b['lines']
        ind = (L[1][0] - L[0][0]) if (nl >= 2 and L[1][0] - L[0][0] > 10) else None
        if ind is None:
            f_ = load_font('Bold' if m_.group(1) else 'Regular', base)
            ind = int(f_.getlength(m_.group(2) + ' '))
        ind = int(round(ind * (base / (size_px * 0.92)) ** 0 * 1.0)) if ind else 0
    maxw_full = maxw; maxw = maxw - ind
    size = base
    xr = max(l[2] for l in b['lines'])
    flow = b['align'] == 'left' and not heading and nl >= 1 and b['id'] not in LAB and is_body(b, zh)
    if flow:                                                          # 內文：寬度上限＝整欄右緣，再由插圖偵測縮窄
        xr = max(xr, col_right(p, b, blocks)); maxw = max(maxw, xr - x0 - ind)
    for _ in range(4):                                                # 圖示大小跟最後字級一致
        eng = Engine(styles=st, icons=ICON)
        z = with_icons(zh, icol, size)
        w_ = maxw
        for _2 in range(4):                                           # v2：依實際排到的列偵測右側插圖，算可用寬度
            items, sz = eng.layout_block([brk(z)], (x0 + x1) / 2, w_ , y0, bot, y0, 'top', base_size=size,
                                         min_size=(max(16, int(base / k * 0.62)) if shrink else size), leading=BODY_LEADING if not heading else 1.2, par_gap=0.3, balance=(b['align'] != 'left'), italic_delta=idelta)
            if not flow: break
            ya = min(it['cy'] for it in items) - 0.5 * sz; yb = max(it['cy'] for it in items) + 0.5 * sz   # 只看字身高度：0.7 會碰到上一段的膠囊、框線
            fw = free_w(p, x0 + ind, max(xr, x0 + maxw_full) + 4, ya, yb) + ind
            if fw >= w_ + ind - 2 or fw < 0.45 * (xr - x0): break
            w_ = fw - ind
        if b['align'] == 'left' and len(items) > 1 and eng.width_of(items[-1]['segs']) < 2.6 * sz:   # 末行孤字：寬度逐步縮小，找最寬、行數不變、末行至少約 3 字的寬度（不再整段平衡、壓窄）
            n0 = len(items); w2 = int(w_) - 8
            while w2 > 0.55 * w_:
                it2, sz2 = eng.layout_block([brk(z)], (x0 + x1) / 2, w2, y0, bot, y0, 'top', base_size=size,
                                            min_size=(max(16, int(base / k * 0.62)) if shrink else size), leading=BODY_LEADING if not heading else 1.2, par_gap=0.3, balance=False, italic_delta=idelta)
                if len(it2) != n0 or sz2 != sz: break
                if eng.width_of(it2[-1]['segs']) >= 2.6 * sz: items = it2; break
                w2 -= 8
        if sz == size or not shrink: break
        size = sz
    if flow:                                                          # 繞圖排：插圖旁的行短、插圖下方恢復全寬
        e3 = Engine(styles=dict(st, rule=dict(st['rule'], size=sz), label=dict(st['label'], size=sz), head=dict(st['head'], size=sz)), icons=ICON)
        xl_ = max(xr, x0 + maxw_full)
        shp = shape_wrap(p, e3, with_icons(zh, icol, sz), x0, xl_, y0, sz, ind)
        if shp and len(shp) > 1 and e3.width_of(shp[-1]['segs']) < 2.6 * sz:   # 末行孤字（「…悔恨／標記」）：逐步縮窄，行數不變、末行至少約 3 字
            x2 = xl_ - 8
            while x2 > x0 + 0.55 * (xl_ - x0):
                s2_ = shape_wrap(p, e3, with_icons(zh, icol, sz), x0, x2, y0, sz, ind)
                if len(s2_) != len(shp): break
                if e3.width_of(s2_[-1]['segs']) >= 2.6 * sz: shp = s2_; break
                x2 -= 8
        if shp and (bot_override is not None or shp[-1]['cy'] + 0.62 * sz <= bot + 2):
            items, eng = shp, e3
    if nlm == 1 and len(items) > 1 and not heading and b['align'] == 'left':   # 原文一行的短項目（配件清單等）：中文被擠成兩行時，縮字（最多到 0.8 倍）維持一行
        for s2 in range(sz - 1, int(sz * 0.8) - 1, -1):
            st2 = dict(st, rule=dict(st['rule'], size=s2), label=dict(st['label'], size=s2), head=dict(st['head'], size=s2))
            e2 = Engine(styles=st2, icons=ICON)
            it2, _s = e2.layout_block([brk(with_icons(zh, icol, s2))], (x0 + x1) / 2, w_, y0, bot, y0, 'top', base_size=s2, min_size=s2,
                                      leading=BODY_LEADING, par_gap=0.3, balance=False)
            if len(it2) == 1:
                items, sz, eng = it2, s2, e2; break
    quote_r = None
    if nlm >= 2 and not heading and '——' in zh:                       # 引言＋人名（原文人名另起一行、靠右）：從「——」前斷開，人名行靠右
        ids_ = [c['id'] for c in blocks]; fl = []
        for c in blocks[ids_.index(b['id']) + 1:]:
            if c['id'] in MERGED: fl.append(c)
            else: break
        if fl and fl[-1]['bbox'][2] >= b['bbox'][2] - 40 and fl[-1]['bbox'][0] > b['bbox'][0] + 100:
            i5 = zh.rfind('——'); p1, p2 = zh[:i5].rstrip(), zh[i5:]
            if p1.startswith('[i]') and p2.endswith('[/i]'): p1, p2 = p1 + '[/i]', '[i]' + p2
            rb = limits(p, b, blocks); found = None
            for s5 in range(sz, int(sz * 0.85) - 1, -1):                     # 優先：引言一行＋人名一行；行距照原書（引言和人名是一組，排得緊）
                e5 = Engine(styles=dict(st, rule=dict(st['rule'], size=s5), label=dict(st['label'], size=s5), head=dict(st['head'], size=s5)), icons=ICON)
                it5, _ = e5.layout_block([brk(with_icons(p1, icol, s5)), brk(with_icons(p2, icol, s5))], (x0 + x1) / 2, maxw, y0, 10 ** 6, y0, 'top',
                                         base_size=s5, min_size=s5, leading=1.2, par_gap=0.0, balance=False, italic_delta=idelta)
                if s5 < sz and items[-1]['cy'] + 0.62 * sz <= rb + 1: break       # 拆開要縮字、原本的排法放得下：維持原排法（人名接在引言後面）
                if it5[-1]['cy'] + 0.62 * s5 <= rb + 1 and len(it5) == 2: found = (it5, e5, s5, True); break
                it6, _ = e5.layout_block([brk(with_icons(zh, icol, s5))], (x0 + x1) / 2, maxw, y0, 10 ** 6, y0, 'top',   # 同字級不拆（人名接在引言後面）放得下就用不拆的
                                         base_size=s5, min_size=s5, leading=1.2, par_gap=0.0, balance=False, italic_delta=idelta)
                if it6[-1]['cy'] + 0.62 * s5 <= rb + 1 and len(it6) <= nlm: found = (it6, e5, s5, False); break
            if found:
                items, eng, sz = found[:3]
                if found[3]: quote_r = fl[-1]['bbox'][2]
    if capm and len(items) >= 2:                                      # 含括號的圖說（「4 塊玩家圖板(附 4 個塑膠聲望標記)」）：分兩行時在括號前斷
        # 只用在括號在句尾的圖說（2026-12-23：「[b]信號槍 (FLARE GUN)：[/b]即使…」被切成「信號槍／(FLARE GUN)：…」）
        m2 = re.search(r'[（(][^（()）]*[)）][。．.]?\s*$', re.sub(TAG_RE, '', zh)) and list(re.finditer(r'[（(]', zh))[-1]
        if m2 and re.sub(TAG_RE, '', zh[:m2.start()]).strip():
            e4 = Engine(styles=dict(st, rule=dict(st['rule'], size=sz), label=dict(st['label'], size=sz), head=dict(st['head'], size=sz)), icons=ICON)
            it4, s4 = e4.layout_block([brk(with_icons(zh[:m2.start()].rstrip(), icol, sz)), brk(with_icons(zh[m2.start():], icol, sz))], (x0 + x1) / 2, w_, y0, bot, y0, 'top',
                                      base_size=sz, min_size=sz, leading=BODY_LEADING, par_gap=0.0, balance=False)
            if len(it4) == 2 and len(items) >= 2 and it4[-1]['cy'] + 0.62 * sz <= max(bot, items[-1]['cy'] + 0.62 * sz) + 1: items, eng = it4, e4
    for i_, it in enumerate(items):
        w = eng.width_of(it['segs'])
        if b['align'] == 'left': it['cx'] = x0 + (ind if i_ > 0 else 0) + w / 2; it['x0'] = x0 + (ind if i_ > 0 else 0)
        if ralign is not None: it['cx'] = ralign - w / 2; it['x0'] = ralign - w
        if quote_r is not None and i_ == len(items) - 1: it['cx'] = quote_r - w / 2; it['x0'] = quote_r - w
        if calign is not None: it['cx'] = calign; it['x0'] = calign - w / 2
    if heading and k > 1.0 and len(items) > 1:                       # 放大的小標題：縮字（不小於內文）能排成一行就排一行
        floor_ = round(BODY_PT * S * 0.92 * k)
        for s2 in range(sz - 1, floor_ - 1, -1):
            e2 = Engine(styles=dict(st, rule=dict(st['rule'], size=s2), label=dict(st['label'], size=s2), head=dict(st['head'], size=s2)), icons=ICON)
            it2, _s = e2.layout_block([brk(with_icons(zh, icol, s2))], (x0 + x1) / 2, w_, y0, bot, y0, 'top', base_size=s2, min_size=s2,
                                      leading=1.2, par_gap=0.3, balance=False)
            if len(it2) == 1:
                items, sz, eng = it2, s2, e2
                if b['align'] == 'left':                                  # 重排成一行後要重新靠左（否則以中心定位，往左超出邊線：EUPoP 第 42 頁章標題，2026-12-24）
                    w = eng.width_of(items[0]['segs']); items[0]['x0'] = x0; items[0]['cx'] = x0 + w / 2
                break
    if heading and nl >= 2 and len(items) < nl:                       # 兩行英文標題變成一行中文：貼齊原本最後一行（下方常有分隔線）
        dy = (b['lines'][-1][1] + b['lines'][-1][3]) / 2 - items[-1]['cy']
        if dy > 0:
            for it in items: it['cy'] += dy
    if heading and k > 1.0 and b['align'] == 'left':                  # 放大的小標題：字底對齊原文基線、往上長（標題上方的空間通常比下方大，往下長會貼到內文）
        dy = (b['lines'][-1][3] - 0.22 * size_px - 0.40 * sz) - items[-1]['cy']
        if dy < 0:
            for it in items: it['cy'] += dy
        items, sz, eng = clear_above(p, b, items, sz, eng, st, zh, icol, bot)
    items, sz, eng = fit_band(p, b, items, sz, eng, st, zh, icol)
    return items, base, sz
BANDS = {}
def band_of(p, b):
    """一行字壓在色條上（紅色章標題條、膠囊）時，回傳色條上下緣 (top, bot)，否則 None。
    PDF 行框左右外側 6～36px 各取一條：和行中心列顏色相近的連續列＝色條。條件：色條上下各有一列「本身均勻、但和色條不同色」
    的邊界（大片色塊、紙面沒有邊界；被上方卡牌、下方文字列夾住的紙面，文字列不均勻，也不算：EUPoP 12-44 圖說曾被誤判）；
    色條要包住整行字；文字色和色條色要有明顯差別；左右兩側都量到時上下緣要一致（差 ≤ 3px）。靠左的章標題色條左邊常只比字多十幾 px，只有一側量得到。"""
    if b['id'] in BANDS: return BANDS[b['id']]
    O = page('o', p).astype(np.int16); H, Wd = O.shape[:2]
    x0, y0, x1, y1 = b['lines'][0]; lh = y1 - y0; res = []
    Y0, Y1 = max(0, y0 - lh), min(H, y1 + lh); yc = (y0 + y1) // 2 - Y0
    uni = lambda row: (np.abs(row - np.median(row, axis=0)).max(axis=1) <= 30).mean() >= 0.9
    tc = np.array([int(text_colour(p, b)[i:i + 2], 16) for i in (1, 3, 5)])
    for xa, xb in ((x1 + 6, x1 + 36), (x0 - 36, x0 - 6)):
        if xa < 0 or xb > Wd: continue
        S_ = O[Y0:Y1, xa:xb]; ref = np.median(S_[yc], axis=0)
        ok = (np.abs(S_ - ref).max(axis=2) <= 30).mean(axis=1) >= 0.9
        if not ok[yc]: continue
        t = bt = yc
        while t > 0 and ok[t - 1]: t -= 1
        while bt < len(ok) - 1 and ok[bt + 1]: bt += 1
        if t < 3 or bt > len(ok) - 4 or bt - t > 1.6 * lh: continue
        if bt - t < 0.8 * lh or Y0 + t > y0 + 0.25 * lh or Y0 + bt < y1 - 0.25 * lh: continue   # 色條要包住整行字（只是行旁的細線、圖說旁的指示線不算）
        ea, eb = S_[t - 3], S_[bt + 3]
        if not (uni(ea) and uni(eb)) or min(np.abs(ea - ref).mean(), np.abs(eb - ref).mean()) < 50 or np.abs(tc - ref[::-1]).max() < 80: continue
        res.append((Y0 + t, Y0 + bt))
    if len(res) == 2 and (abs(res[0][0] - res[1][0]) > 3 or abs(res[0][1] - res[1][1]) > 3): res = []
    BANDS[b['id']] = (min(r[0] for r in res), max(r[1] for r in res)) if res else None
    return BANDS[b['id']]
def ink_span(it):
    """一行實際墨跡的上下範圍（相對 cy）：文字用字型量（排法和 GIMP、11 預覽一樣是 anchor 'lm'），圖示用高度"""
    t_, b_ = [], []
    for s_ in it['segs']:
        if s_['type'] == 'text' and s_['text'].strip():
            bb = load_font(s_.get('weight', 'Regular'), s_['size']).getbbox(s_['text'], anchor='lm'); t_.append(bb[1]); b_.append(bb[3])
        elif s_['type'] == 'icon':
            hh = s_.get('h') or ICON.get(s_.get('id'), {}).get('h', 0); t_.append(-hh / 2); b_.append(hh / 2)
    return (min(t_), max(b_)) if t_ else (-0.47 * seg_size(it), 0.47 * seg_size(it))
def fit_band(p, b, items, sz, eng, st, zh, icol):
    """色條上的一行字（章標題）：中文墨跡置中在色條上下緣之間，上下至少留 max(4px, 色條高 6%)，放不下就縮字。
    原本用 PDF 行框定位：行框下半含英文下伸部的空間，全大寫標題的字心在行框中心之上，
    中文對齊行框中心會整體偏下，字底超出色條（EUPoP 章標題「2. 遊戲概覽」等，2026-12-24）。
    墨跡高度要用字型實際量：「圖」「寫」這類字比一般字高，用固定比例估會碰到色條上緣。"""
    if len(items) != 1 or len(b['lines']) != 1: return items, sz, eng
    bd = band_of(p, b)
    if not bd: return items, sz, eng
    top, bot = bd; h = bot - top + 1; m = max(4, 0.06 * h)
    while True:
        t_, b_ = ink_span(items[0])
        if b_ - t_ <= h - 2 * m or sz <= 16: break
        s2 = sz - 1                                                         # 放不下：縮 1px 再量
        e2 = Engine(styles=dict(st, rule=dict(st['rule'], size=s2), label=dict(st['label'], size=s2), head=dict(st['head'], size=s2)), icons=ICON)
        it2 = e2.single_line(with_icons(zh, icol, s2), 'rule', 0, 0, max_w=None); w2 = e2.width_of(it2['segs'])
        if 'x0' in items[0]: it2['x0'] = items[0]['x0']; it2['cx'] = it2['x0'] + w2 / 2
        else: it2['cx'] = items[0]['cx']
        items, sz, eng = [it2], s2, e2
    items[0]['cy'] = (top + bot) / 2 - (t_ + b_) / 2
    return items, sz, eng
def clear_above(p, b, items, sz, eng, st, zh, icol, bot):
    """往上長的標題不可碰到上方的分隔線、框線（原書標題上方常有繩索、花邊）：
    先往下移（不超過下方可用空間），還是碰到就縮字（一行的標題）。
    （異教徒第 8 頁「女巫與獵巫人各自的目標」碰到繩索線，當時手動左移＋縮字，結果超出左邊線）"""
    x0, y0 = b['bbox'][0], b['bbox'][1]
    for _ in range(12):
        top = min(it['cy'] - 0.5 * sz for it in items); low = max(it['cy'] + 0.5 * sz for it in items)
        xl = min(it.get('x0', it['cx']) for it in items); xr = max(2 * it['cx'] - it.get('x0', it['cx']) for it in items)
        if top >= y0 - 2: return items, sz, eng                                 # 沒有超出原文上緣
        win = obstacle(p)[max(0, int(top) - 10):int(y0), max(0, int(xl)):int(xr)]
        rows = np.nonzero(win.sum(axis=1) > max(4, 0.01 * (xr - xl)))[0] if win.size else []
        if not len(rows): return items, sz, eng
        need = (max(0, int(top) - 10) + int(rows[-1]) + 12) - top               # 字頂要在障礙物下緣 12px 以下
        room = bot - low
        dy = min(need, max(0, room))
        for it in items: it['cy'] += dy
        if dy >= need - 0.5 or len(items) > 1: return items, sz, eng
        s2 = sz - 2                                                             # 下方也沒空間：縮 2px 再試（字底仍對齊原基線）
        e2 = Engine(styles=dict(st, rule=dict(st['rule'], size=s2), label=dict(st['label'], size=s2), head=dict(st['head'], size=s2)), icons=ICON)
        it2 = e2.single_line(with_icons(zh, icol, s2), 'rule', 0, 0, max_w=None); w2 = e2.width_of(it2['segs'])
        it2['x0'] = items[0].get('x0', items[0]['cx'] - w2 / 2); it2['cx'] = it2['x0'] + w2 / 2
        it2['cy'] = items[0]['cy'] - dy + 0.40 * sz - 0.40 * s2
        items, sz, eng = [it2], s2, e2
    return items, sz, eng
def fits(p, b, blocks, k):
    _, base, sz = layout(p, b, blocks, k); return sz >= base
def side_graphic(p, b):
    x0, y0, x1, y1 = b['bbox']
    ob = obstacle(p)[y0:y1, max(SIDE_FRAME, x0 - 130):max(SIDE_FRAME, x0 - 12)].copy()   # 頁面左側邊框（x < side_frame_px）不算
    if not ob.size: return False
    n, lab, st, _ = cv2.connectedComponentsWithStats(ob)                    # 從檢查範圍左邊界延伸進來的（別欄的標題框、框線）不算，只算完整落在範圍內的圖示
    for i in range(1, n):
        if st[i][0] == 0: ob[lab == i] = 0
        elif st[i][3] >= 0.8 * ob.shape[0] and st[i][2] <= 30: ob[lab == i] = 0     # 細長直線（框的左框線）不是圖示
    return ob.sum() > 0.03 * ob.size
TAG_RE = r'(?:\[/?[bih]\]|\[c=#[0-9a-fA-F]{6}\]|\[/c\])|\{[^}]*\}'
def short_item(b):
    """短項目（配件清單、圖旁的一行說明）：三行以內、沒有句號的短句"""
    plain = re.sub(TAG_RE, '', ZH.get(b['id'], ''))
    return len(b['lines']) <= 3 and len(plain) <= 26 and '。' not in plain
SHORT_G = set()                                                        # 全由短項目組成、和上下相隔一行以上的組（各自對準原位置排）
TB = {}; ROWMED = {}
def tint_box(p, b, blocks):
    """段落是否在「強調色塊」裡（例：條列中特別重要的一步，底下鋪一條淡紅色色帶）：
    去英文底圖上，段落範圍的底色往上下延伸到顏色改變處，色塊上下緣離段落都在 3 行內、色塊外上下兩側的顏色都和色塊不同 → 回傳 (上緣, 下緣)。
    淡色色塊和紙色差異小（RGB 差約 20），障礙物偵測看不到；不處理的話前一段放大後會把這段推出色塊。"""
    if b['id'] in TB: return TB[b['id']]
    x0, y0, x1, _ = b.get('ubbox', b['bbox']); y1 = eff_y1(b, blocks); size_px = b['size'] * S; res = None
    if x1 - x0 > 60:
        key = (p, int(x0) // 10, int(x1) // 10)
        if key not in ROWMED:
            ROWMED[key] = np.median(page('b', p)[:, int(x0) + 10:int(x1) - 10].astype(np.int16), axis=1)   # 每列中位色
        rm = ROWMED[key]; H = len(rm)
        c_in = np.median(rm[int(y0):int(y1)], axis=0)
        def same(y): return np.abs(rm[y] - c_in).max() <= 6
        top = int(y0)
        while top > 0 and same(top - 1): top -= 1
        bot = int(y1)
        while bot < H - 1 and same(bot + 1): bot += 1
        if y0 - top < 3 * size_px and bot - y1 < 3 * size_px and top > 40 and bot < H - 40:
            up = np.median(rm[max(0, top - 40):top - 10], axis=0); dn = np.median(rm[bot + 10:bot + 40], axis=0)
            if np.abs(up - c_in).max() > 10 and np.abs(dn - c_in).max() > 10: res = (top, bot)
    TB[b['id']] = res; return res
TINT_LINKS = []; TINT_K = {}; TINTED = set()
def tint_families(G):
    """被色塊切開的組（原本會串成一組）→ 同一家族"""
    fam = []
    for a, c in TINT_LINKS:
        ga = next((g[0]['id'] for g in G if any(x['id'] == a for x in g)), None); gc = next((g[0]['id'] for g in G if any(x['id'] == c for x in g)), None)
        if ga is None or gc is None: continue
        hit = [f for f in fam if ga in f or gc in f]
        new = {ga, gc}.union(*hit) if hit else {ga, gc}
        fam = [f for f in fam if f not in hit] + [new]
    return fam
def chains(p, blocks):
    """同一欄、左右對齊、中間沒有插圖的連續內文段落串成一組（v2：段落可上下遞補空間）。
    短項目之間相隔一行以上（配件清單：每項對著旁邊的圖）不串接，各自成組，排在原位置的中心、可往上下空白長大。"""
    body = [b for b in blocks if ZH.get(b['id']) and b['id'] not in KEEP and (is_body(b, ZH[b['id']]) or is_subhead(b))
            and '\n' not in ZH[b['id']] and '\t' not in ZH[b['id']]]   # 逐行對應的段落（目錄、原文分行的短條列）走 leader_lines，不串接（2026-12-22）
            # 段落小標題（is_subhead）也串進同欄的組：小標題跟著內文往下移，後面的段落才能借用下方空間（2026-12-24 EUPoP）
    nxt = {}
    for b in body:
        x0, y0, x1, _ = b['bbox']; y1 = eff_y1(b, blocks)                      # 含併入本段的續行（條列第二行起另成一段、譯文空字串）
        cand = [c for c in blocks if c is not b and c['id'] not in MERGED and c['bbox'][1] > y1 - 5 and min(c['bbox'][2], x1) - max(c['bbox'][0], x0) > 20]
        if not cand: continue
        c = min(cand, key=lambda c: c['bbox'][1])
        if c not in body: continue
        if side_graphic(p, b) or side_graphic(p, c): continue                # 左側緊鄰圖示／圖片的段落對齊圖示，不串接
        if abs(c['bbox'][0] - x0) > 170 or b['align'] != 'left' or c['align'] != 'left': continue   # 左緣相近即可（子條列縮排較深也串接；右側寬度由插圖偵測決定）
        gap = c['bbox'][1] - y1
        if gap > 2.2 * b['size'] * S: continue
        if short_item(b) and short_item(c) and gap >= 1.0 * b['size'] * S: continue   # 配件清單的項目：不串接
        ob = obstacle(p)[int(y1) + 2:int(c['bbox'][1]) - 2, int(min(x0, c['bbox'][0])):int(min(x1, c['bbox'][2]))]
        if ob.size and (ob.sum(axis=1) > max(4, 0.01 * (x1 - x0))).any(): continue
        ta, tc = tint_box(p, b, blocks), tint_box(p, c, blocks)                # 一段在強調色塊裡、另一段不在（或在不同色塊）：不串接，色塊裡的段落固定在色塊內
        if (ta is None) != (tc is None) or (ta and tc and (abs(ta[0] - tc[0]) > 12 or abs(ta[1] - tc[1]) > 12)):
            TINT_LINKS.append((b['id'], c['id'])); TINTED.update(x['id'] for x, t in ((b, ta), (c, tc)) if t); continue
        nxt[b['id']] = c
    heads = [b for b in body if b['id'] not in {c['id'] for c in nxt.values()}]
    out = []
    for h in heads:
        g = [h]
        while g[-1]['id'] in nxt: g.append(nxt[g[-1]['id']])
        out.append(g)
    for g in out:
        if all(short_item(b) for b in g):
            nb = neighbours(p, g, blocks); ln = g[0]['size'] * S
            if (nb[0] is None or g[0]['bbox'][1] - nb[0]['bbox'][3] >= ln) or (nb[1] is None or nb[1]['bbox'][1] - g[-1]['bbox'][3] >= ln):
                SHORT_G.update(b['id'] for b in g)
    return out
def neighbours(p, g, blocks):
    """組的上一個、下一個文字段落（水平有重疊）"""
    x0 = min(b['bbox'][0] for b in g); x1 = max(b['bbox'][2] for b in g); y0 = g[0]['bbox'][1]; y1 = g[-1]['bbox'][3]
    def ov(c): return min(c['bbox'][2], x1) - max(c['bbox'][0], x0) > 20 and (ZH.get(c['id']) or c['id'] in KEEP) and c not in g
    up = [c for c in blocks if ov(c) and c['bbox'][3] <= y0 + 5]; dn = [c for c in blocks if ov(c) and c['bbox'][1] >= y1 - 5]
    return (max(up, key=lambda c: c['bbox'][3]) if up else None, min(dn, key=lambda c: c['bbox'][1]) if dn else None)
def slot(p, g, blocks, xs=None):
    """短項目組可用的上下範圍：鄰居也是短項目→各用一半間距；鄰居是標題→留 0.35 行；鄰居是會往下長的內文→不可往上長。
    xs＝中文實際排出的左右範圍（上方插圖只看這個範圍，原文較寬時旁邊的圖不算）"""
    x0 = min(b['bbox'][0] for b in g); x1 = max(b['bbox'][2] for b in g); y0 = g[0]['bbox'][1]; y1 = g[-1]['bbox'][3]
    if xs: x0, x1 = xs
    ln = g[0]['size'] * S; pv, nx = neighbours(p, g, blocks)
    if pv is None: lo = 60
    elif pv['id'] in SHORT_G: lo = (pv['bbox'][3] + y0) / 2 + 0.1 * ln
    elif pv['heading'] or not is_body(pv, ZH.get(pv['id'], '')) or pv['id'] in KEEP: lo = pv['bbox'][3] + 0.35 * ln
    else: lo = y0
    ob = obstacle(p)[int(max(0, lo)):int(y0) - 4, int(x0):int(x1)]      # 上方的插圖、框線
    if ob.size:
        rows = np.nonzero(ob.sum(axis=1) > max(4, 0.01 * (x1 - x0)))[0]
        if len(rows): lo = max(lo, int(max(0, lo)) + int(rows[-1]) + 16)
    hi = limits(p, g[-1], blocks)
    if nx is not None:
        if nx['id'] in SHORT_G: hi = min(hi, (y1 + nx['bbox'][1]) / 2 - 0.1 * ln)
        elif nx['heading']: hi = min(hi, nx['bbox'][1] - 0.35 * ln)
    center = pv is None or y0 - pv['bbox'][3] >= ln                     # 和上一段相隔一行以上：對準原位置中心；否則對齊原本上緣
    return min(lo, y0), max(hi, y1), center
def seg_size(it):
    """一行的字級；只有圖示的行（換行後一行只剩圖示）用圖示高度（2026-12-24）"""
    t = [s_['size'] for s_ in it['segs'] if s_['type'] == 'text']
    return max(t) if t else max([s_.get('h') or ICON.get(s_.get('id'), {}).get('h', 30) for s_ in it['segs']] or [30])
def layout_group(p, g, blocks, k):
    """依序排：每段從上一段結束處＋原段距開始；回傳 (每段 items, 是否放得下)"""
    y = g[0]['bbox'][1]; res = []; bot = limits(p, g[-1], blocks); same = True
    for i, b in enumerate(g):
        items, base, sz = layout(p, b, blocks, k, top=y, bot_override=10 ** 6, shrink=False)
        end = max(it['cy'] + 0.62 * seg_size(it) for it in items)
        res.append(items)
        nlm_ = len(b['lines']) + merged_lines(b, blocks)
        if sz < base or len(items) > (1 if nlm_ == 1 else nlm_ + 1): same = False   # 短項目：原文一行的不可斷成兩行、不可縮字（含併入的行）
        if i + 1 < len(g): y = end + max(8, g[i + 1]['bbox'][1] - eff_y1(b, blocks))
    if g[0]['id'] in SHORT_G:                                            # 短項目組：放在原位置中心，夾在可用範圍內
        allit = [it for r in res for it in r]
        lo, hi, center = slot(p, g, blocks, (min(it.get('x0', it['cx']) for it in allit) - 10, max(2 * it['cx'] - it.get('x0', it['cx']) for it in allit) + 10))
        T = min(it['cy'] - 0.5 * seg_size(it) for it in allit); h = end - T
        top = ((g[0]['bbox'][1] + g[-1]['bbox'][3]) / 2 - h / 2) if center else g[0]['bbox'][1]
        top = max(lo, min(top, hi - h)); dy = top - T
        for it in allit: it['cy'] += dy
        return res, top + h <= hi + 0.5 and same
    return res, end <= bot + 1
LEADER_WARN = []
def leader_lines(p, b, k=1.0):
    """目錄、索引：譯文以 \\n 分行，第 i 行排在原文第 i 行的位置；行內 \\t 分左右：左欄靠左、右欄（頁碼）靠原行右端，中間補點線。
    放不下時整段一起縮小字級，同一段字級一致。
    k＝全頁倍率：逐行段落也照全頁倍率放大（勝利條件這類分行條列原本一律維持原大小，比同頁內文小一截），
    但不超過「行距 ÷ 1.15」（逐行對應原行位置，行距緊的索引、名詞表不會疊在一起）。"""
    rows = ZH[b['id']].split('\n'); L = b['lines']
    if len(rows) != len(L): LEADER_WARN.append((b['id'], len(rows), len(L)))
    col = text_colour(p, b); base = round(b['size'] * S * 0.92 * k)
    if len(L) >= 2:
        base = min(base, max(round(b['size'] * S * 0.92), int(min(L[i + 1][1] - L[i][1] for i in range(len(L) - 1)) / 1.15)))
    def eng_for(c, size):
        st = dict(rule=dict(weight='Regular', size=size, color=c), label=dict(weight='Bold', size=size, color=c),
                  head=dict(weight='Bold', size=size, color=c), quote_color=c)
        return Engine(styles=st, icons=ICON)
    for size in range(base, 15, -1):
        items = []; ok = True
        for i, row in enumerate(rows[:len(L)]):
            x0, y0, x1, y1 = L[i]; cy = (y0 + y1) / 2
            mm = re.fullmatch(r'\[([ruk])\](.*)\[/\1\]', row)              # 整行同色（例：索引的擴充條目整行藍字，含點線）
            eng = eng_for(COLMAP[mm.group(1)] if mm else col, size)
            if mm: row = mm.group(2)
            dot_w = eng.tw('.', 'Regular', size)
            left, _, right = row.partition('\t')
            itl = eng.single_line(with_icons(left, col, size), 'rule', 0, cy, max_w=None); wl = eng.width_of(itl['segs'])
            itl['x0'] = x0; itl['cx'] = x0 + wl / 2; items.append(itl)
            if not right:
                if x0 + wl > max(x1, b['bbox'][2]) + 0.6 * size: ok = False   # 行內有定位點空白（縮寫表「CB　Casus Belli」）時，行範圍只量到前半：可用到整段右緣
                continue
            itr = eng.single_line(with_icons(right, col, size), 'rule', 0, cy, max_w=None); wr = eng.width_of(itr['segs'])
            itr['x0'] = x1 - wr; itr['cx'] = x1 - wr / 2; items.append(itr)
            gap = (x1 - wr - 0.25 * size) - (x0 + wl + 0.25 * size)
            if gap < 2 * dot_w: ok = False; continue
            n = int(gap // dot_w); dx0 = x1 - wr - 0.25 * size - n * dot_w
            itd = eng.single_line('.' * n, 'rule', 0, cy, max_w=None); itd['x0'] = dx0; itd['cx'] = dx0 + n * dot_w / 2; items.append(itd)
        if ok: return items
    LEADER_WARN.append((b['id'], 'does not fit'))
    return items
def plan_size(v):
    return max([s['size'] for it in v['items'] for s in it['segs'] if s['type'] == 'text'] or [seg_size(it) for it in v['items']] or [0])
def same_style_uniform(p, blocks, plan):
    """同一欄、上下相鄰（相隔 2.5 行內）、原文字級和字型都相同的非內文段落（信件本文＋署名、同一段引言拆成兩段）：字級一致，取最小。
    （原本各自放大到放得下的最大字級：信件本文長、只放大到 1.14 倍，署名短、放大到 1.29 倍，署名比本文大一截）"""
    cand = [b for b in blocks if b['id'] in plan and not b['heading'] and b['id'] not in LAB and not is_body(b, ZH.get(b['id'], ''))
            and '\n' not in ZH.get(b['id'], '') and '\t' not in ZH.get(b['id'], '')]
    cand.sort(key=lambda b: b['bbox'][1]); runs = []
    for b in cand:
        for r in runs:
            a = r[-1]
            if (abs(a['size'] - b['size']) < 0.3 and a['font'] == b['font'] and abs(a['bbox'][0] - b['bbox'][0]) <= 80
                    and 0 <= b['bbox'][1] - eff_y1(a, blocks) < 2.5 * b['size'] * S):
                r.append(b); break
        else: runs.append([b])
    for r in runs:
        if len(r) < 2: continue
        tgt = min(plan_size(plan[b['id']]) for b in r)
        for b in r:
            if plan_size(plan[b['id']]) <= tgt: continue
            heading_k = 0.86 if b['heading'] else 0.92
            items, _, _ = layout(p, b, blocks, tgt / (b['size'] * S * heading_k), shrink=False, bot_override=10 ** 6, idelta=0)
            plan[b['id']]['items'] = items
def best_k(p, g, blocks):
    ks = [round(1 + 0.02 * i, 2) for i in range(int((KMAX - 1) / 0.02) + 1)]; best = None
    for k in ks:
        if layout_group(p, g, blocks, k)[1]: best = k
        else: break
    return best
if __name__ == '__main__':
    scan = 'scan' in sys.argv[1:]
    PAGES = [a for a in sys.argv[1:] if a.isdigit()]; SUF = ('_' + '_'.join(PAGES)) if PAGES else ''   # 可指定頁面、平行執行，各存一份再合併
    plan = {}; rep = []; kpage = {}; grp_log = []
    for p, blocks in B.items():
        if PAGES and p not in PAGES: continue
        p = int(p)
        G = chains(p, blocks); gk = [(g, best_k(p, g, blocks)) for g in G]
        def g_area(g):                                                           # 組的文字量＝行數（含併入的續行）× 行寬
            return sum((len(b['lines']) + merged_lines(b, blocks)) * (b.get('ubbox', b['bbox'])[2] - b['bbox'][0]) for b in g)
        wv = sorted((v, g_area(g)) for g, v in gk if v is not None)
        kp = 1.0
        if wv:                                                                   # 全頁倍率：依文字量加權的中位數；更擠的組用自己能放的最大倍率
            tot = sum(n for _, n in wv); acc = 0                                 # （舊做法「依段落數的第 25 百分位」：卡牌旁一堆一行的小標籤、說明框
            for v, n in wv:                                                      #   緊貼圖片放不大，整頁內文被拖到 1.0～1.06 倍，使用者指出字太小）
                acc += n; kp = v
                if acc >= 0.5 * tot: break
        for fam in tint_families(G):                                             # 被色塊（強調底色）切開的同一串條列：字級一致，取最小倍率
            vs = [min(kp, v) for g, v in gk if v is not None and g[0]['id'] in fam]
            if vs:
                for g, v in gk:
                    if g[0]['id'] in fam: TINT_K[g[0]['id']] = min(vs)
        kpage[p] = kp
        print('page', p, 'k', kp, '| groups', len(G), 'multi', sum(len(g) > 1 for g in G), '| tight', sorted([(g[0]['id'], len(g), v) for g, v in gk], key=lambda t: t[2] or 0)[:5])
        if scan: continue
        done = set()
        UK = {}
        for U in UNIFORM:
            vs = [min(kp, v) if v else 1.0 for g, v in gk if any(b['id'] in U for b in g)]
            if vs:
                for bid in U: UK[bid] = min(vs)
        for bid, kt in TINT_K.items():
            UK[bid] = min(UK.get(bid, 9), kt)
        cols_ = []                                                              # 同一欄的配件清單項目：字級一致（取該欄最小的倍率；原倍率就放不下的項目另外縮字）
        for g, v in gk:
            if g[0]['id'] not in SHORT_G or v is None: continue
            for c_ in cols_:
                if abs(c_[0] - g[0]['bbox'][0]) <= 80: c_[1].append((g, v)); break
            else: cols_.append((g[0]['bbox'][0], [(g, v)]))
        def col_k(mem):                                                         # 該欄第 15 百分位的倍率：個別特別擠的項目（緊貼圖片）自己縮，不拖累整欄
            vs_ = sorted(min(kp, v) for _, v in mem); return vs_[int(0.15 * len(vs_))]
        for _, mem in cols_:
            kc = col_k(mem)
            for g, _ in mem: UK[g[0]['id']] = min(UK.get(g[0]['id'], 9), kc)
        print('  list columns', [(x_, col_k(m_), len(m_)) for x_, m_ in cols_])
        for g, v in gk:
            k = min(kp, v) if v else None
            if k is not None and g[0]['id'] in UK: k = min(k, UK[g[0]['id']])
            if k is None:                                                       # 原本就放不下：照 v1 方式逐段縮字
                for b in g:
                    items, base, sz = layout(p, b, blocks, 1.0)
                    plan[b['id']] = dict(page=p, name=b['id'], items=items); rep.append((b['id'], base, sz)); done.add(b['id'])
                continue
            res, ok = layout_group(p, g, blocks, k)
            for b, items in zip(g, res):
                plan[b['id']] = dict(page=p, name=b['id'], items=items); done.add(b['id'])
                rep.append((b['id'], round(b['size'] * S * 0.92 * k), round(b['size'] * S * 0.92 * k)))
            grp_log.append((g[0]['id'], len(g), k))
        for b in blocks:
            if not ZH.get(b['id']) or b['id'] in KEEP or b['id'] in done: continue
            if '\t' in ZH[b['id']] or '\n' in ZH[b['id']]:                        # 目錄／索引：逐行對應原行位置；\t 左右兩欄，中間補點線
                items = leader_lines(p, b, kp if (wv and (is_body(b, ZH[b['id']]) or b['size'] >= BODY_PT - 0.3)) else 1.0); plan[b['id']] = dict(page=p, name=b['id'], items=items)
                sz0 = next((sg['size'] for it in items for sg in it['segs'] if 'size' in sg), 0)   # 行首可能是圖示（沒有字級）
                rep.append((b['id'], sz0, sz0)); continue
            ks = kp if wv else KMAX                                             # 沒有內文段落的頁（配件頁）：小字、標籤用放大上限試，放不下再降
            body_px = BODY_PT * S * 0.92 * kp
            if b['id'] in LAB:                                                  # 並排標籤（圖解、配件名稱）：也照全頁倍率放大；不可碰到圖、其他段落、彼此黏在一起
                v = LAB[b['id']]; col = text_colour(p, b); base0 = b['size'] * S * 0.92
                def lab_items(size):
                    eng = Engine(styles=dict(rule=dict(weight='Regular', size=size, color=col), label=dict(weight='Bold', size=size, color=col)), icons=ICON); out, rects = [], []
                    for lab in v['items']:
                        r = lab['rect']; lines = lab['text'].split(chr(10)); lh = round(size * 1.2)
                        cy0 = (r[1] + r[3]) / 2 - (len(lines) - 1) * lh / 2
                        le = eng if not (lab.get('color') or lab.get('weight')) else Engine(styles=dict(rule=dict(
                            weight=lab.get('weight', 'Regular'), size=size, color=lab.get('color', col)), label=dict(weight='Bold', size=size, color=lab.get('color', col))), icons=ICON)   # 標籤可指定字色、粗細（膠囊裡的名稱）
                        xs_ = []
                        for li, t in enumerate(lines):
                            it = le.single_line(with_icons(t, col, size), 'rule', 0, cy0 + li * lh, max_w=(r[2] - r[0] - 12) if lab.get('color') else None); w = le.width_of(it['segs'])   # 標籤也可含圖示 {ic_XXXX}、[b]（表格格子：「5〔杜卡特〕」）
                            it['cx'] = (r[0] + r[2]) / 2 if lab['align'] == 'center' else r[0] + w / 2
                            if lab['align'] != 'center': it['x0'] = r[0]
                            out.append(it); xs_ += [it['cx'] - w / 2, it['cx'] + w / 2]
                        rects.append([min(xs_), cy0 - 0.55 * size, max(xs_), cy0 + (len(lines) - 1) * lh + 0.55 * size])
                    return out, rects
                def lab_ok(rects, size):
                    for i_, a in enumerate(rects):
                        for c in rects[i_ + 1:]:
                            if min(a[3], c[3]) > max(a[1], c[1]) and min(a[2], c[2]) + 0.4 * size > max(a[0], c[0]): return False
                    return rect_clear(p, b, blocks, rects)
                kl = 1.0
                if ks > 1.0 and not any(lab.get('color') for lab in v['items']):  # 膠囊裡的名稱維持原大小
                    for k_ in [round(ks - 0.02 * i, 2) for i in range(int((ks - 1.0) / 0.02))]:
                        if lab_ok(lab_items(round(base0 * k_))[1], round(base0 * k_)): kl = k_; break
                items = lab_items(round(base0 * kl))[0]
                plan[b['id']] = dict(page=p, name=b['id'], items=items); rep.append((b['id'], round(base0), round(base0 * kl))); continue
            kk = 1.0                                                            # 非內文段落：原文比內文大的，跟內文同倍率放大，不可變得比內文小
            if b['heading']:
                if b['size'] < 1.6 * BODY_PT: kk = kp * 0.92 / 0.86                # 小標題（原文不到內文 1.6 倍）：和內文的比例照原書（16pt 標題／11pt 內文＝1.45 倍）
                else:                                                           # 章節大標題原本就夠大，維持原大小；但不可比同頁字級較小的標題小
                    lower = [h['size'] * S * 0.92 * kp for h in blocks if h['heading'] and h['size'] < b['size'] - 0.5 and ZH.get(h['id'])   # （舊判斷「放大後的內文 ×1.1」會隨全頁倍率跳動：
                             and h['id'] not in KEEP and h['size'] < 1.6 * BODY_PT]                                                                 #   倍率 1.2 時 16pt 標題被當成大標題、不放大，只比內文大一點）
                    if lower: kk = max(1.0, min((max(lower) + 2) / (b['size'] * S * 0.86), KMAX * 0.92 / 0.86))
            elif len(b['lines']) >= 2 and b['size'] >= BODY_PT - 0.3: kk = kp   # 字級不小於內文的多行段落（故事背景、引言）
            elif ks > 1.0:                                                      # 圖說、附註這類小字：也照全頁倍率放大，放不下就逐步降到原比例（不縮到比原比例小）
                bo_ = limits(p, b, blocks) - int(0.3 * body_px)
                for k_ in [round(ks - 0.02 * i, 2) for i in range(int((ks - 1.0) / 0.02) + 1)]:
                    it_, b_, s_ = layout(p, b, blocks, k_, bot_override=10 ** 6, shrink=False)
                    if k_ <= 1.0: kk = 1.0; break
                    if max(i2['cy'] + 0.62 * s_ for i2 in it_) <= bo_ and len(it_) <= len(b['lines']) + 1 and rect_clear(p, b, blocks, item_rects(it_)): kk = k_; break
            bo = None
            if kk > 1.0 and not b['heading']: bo = limits(p, b, blocks) - int(0.3 * body_px)   # 和下一段（常是標題）至少留 0.3 行
            items, base, sz = layout(p, b, blocks, kk, bot_override=bo, idelta=(0 if bo is not None else 2))   # 原文就比內文大的斜體段落（故事背景）不再縮 2px
            if b['heading'] and kk > 1.0 and b['align'] != 'left' and len(items) == 1:   # 置中的標題（膠囊框、色條裡）放大後維持原本的垂直中心
                for it in items: it['cy'] -= (sz - round(b['size'] * S * 0.86)) / 2
            plan[b['id']] = dict(page=p, name=b['id'], items=items); rep.append((b['id'], base, sz))
        same_style_uniform(p, blocks, plan)
    if scan: sys.exit()
    font_cache = {}
    def font_fn(w, s):
        if (w, s) not in font_cache:
            font_cache[(w, s)] = load_font(w, s)
        return font_cache[(w, s)]
    def bg_lookup(key, pc, it, x0, y0, x1, y1):
        im = page('b', pc['page']); H, W = im.shape[:2]
        reg = im[int(max(0, y0 - 2)):int(min(H, y1 + 2)), int(max(0, x0 - 4)):int(min(W, x1 + 4))].reshape(-1, 3)[:, ::-1]
        return np.median(reg, axis=0) if len(reg) else np.array([255, 255, 255])
    for v_ in plan.values():                                                    # 只有空格的片段（顏色、粗細切換處）：GIMP 文字圖層寬度約 0，空格會消失 → 併到下一段文字開頭
        for it_ in v_['items']:
            sg = it_['segs']; i_ = 0
            while i_ < len(sg):
                if sg[i_]['type'] == 'text' and not sg[i_]['text'].strip():
                    if i_ + 1 < len(sg) and sg[i_ + 1]['type'] == 'text': sg[i_ + 1]['text'] = sg[i_]['text'] + sg[i_ + 1]['text']; del sg[i_]; continue
                    if i_ > 0 and sg[i_ - 1]['type'] == 'text': sg[i_ - 1]['text'] += sg[i_]['text']; del sg[i_]; continue
                i_ += 1
    cr = contrast_pass(plan, bg_lookup, font_fn, lambda s: 30)
    json.dump(plan, open(W('plan_v2%s.json' % SUF), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    json.dump(dict(kpage=kpage, icons=ICON), open(W('plan_v2_meta%s.json' % SUF), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    shr = [r for r in rep if r[2] < r[1]]
    print('blocks', len(plan), '| shrunk', len(shr), shr[:15])
    print('contrast min before', min(r[3] for r in cr), 'after', min(r[4] for r in cr))
    body_sizes = sorted(s['size'] for v in plan.values() for it in v['items'] for s in it['segs'] if s['type'] == 'text')
    print('sizes', sorted(set(body_sizes)), '| icons', len(ICON))
    print('leader warnings', LEADER_WARN)
