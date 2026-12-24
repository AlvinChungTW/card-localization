# -*- coding: utf-8 -*-
# 規則書：PDF 文字片段 → 行 → 段落（含頁面像素座標、對齊、字級），輸出 <工作資料夾>/blocks.json 與每頁英文 en_pN.txt
# 段落 id 是「頁-序號」。字級 < MIN_PT 的不處理（插圖裡的卡片字）。標題依 book.json 的 heading_font 判斷。
# 圖示字型的字元記成 {icon:X}。只有數字的段落（頁碼）保留原樣。
# 注意：懸掛縮排的條列（範例 B 項、小圓點子項）可能被判成置中，要在 blocks_v2.json 手動改回 left。
import json, re
import numpy as np, cv2
from book import W, S, PW, PH, MIN_PT, BODY_PT, is_icon_font, glyph_prefix, glyph_token, is_heading_font, HEADING_ICON_MERGE, SPLIT_NUMBERED, FIRST_INDENT_SPLIT
from collections import Counter
from book import GLYPH_ICONS
GLYPH_ONLY_KEEP = bool(GLYPH_ICONS)
F = json.load(open(W('frags.json'), encoding='utf-8'))
def px(x, y): return x * S, (PH - y) * S
def imread(p): return cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)   # 中文路徑也讀得到
pages_out = {}
for pi, frs in enumerate(F):
    p = pi + 1
    if not frs: continue
    img = imread(W('pages_orig', f'page_{p}.png'))
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.int16)
    bg = cv2.medianBlur(g.astype(np.uint8), 31).astype(np.int16)
    ink = np.abs(g - bg) > 40
    # 片段 → 行（同一基線 y、同字級；連續片段）
    # 單獨的條列符號片段（InDesign 自動編號常把整頁的「•」放在文字流最後）→ 移到同一基線、右邊緊鄰的文字片段前面（2026-12-24 EUPoP）
    bul = [i for i, f in enumerate(frs) if f['t'].strip() in ('•', '·', '‧', '▪', '■') and f['s'] >= MIN_PT]
    if bul:
        move = {}
        for i in bul:
            f = frs[i]
            cand = [j for j, g in enumerate(frs) if j not in bul and g['t'].strip() and abs(g['y'] - f['y']) < 1.0 and 0 < g['x'] - f['x'] < 3 * f['s']]
            if cand: move[i] = min(cand, key=lambda j: frs[j]['x'])
        if move:
            order = [j for j in range(len(frs)) if j not in move]
            for i, j in move.items(): order.insert(order.index(j), i)
            frs = [frs[j] for j in order]
    lines = []
    # 句中圖示的字級常比內文大（EUPoP：圖示 14pt、內文 10pt，基線低 1pt）→ 依同一基線、緊鄰的文字片段換算成那段文字的 y／字級，
    # 圖示才會和前後文字併成同一行（否則一行被切成「arch Power (」「圖示」「) and Ducats (」好幾段）（2026-12-24）
    eff = {}
    for i, f in enumerate(frs):
        if not (is_icon_font(f['f']) or glyph_prefix(f['f'])) or f['s'] < MIN_PT: continue
        for j in (i - 1, i + 1, i - 2, i + 2):
            if 0 <= j < len(frs) and not is_icon_font(frs[j]['f']) and not glyph_prefix(frs[j]['f']) and frs[j]['s'] >= MIN_PT and frs[j]['t'].strip() \
                    and abs(frs[j]['y'] - f['y']) < 0.25 * f['s'] and abs(frs[j]['x'] - f['x']) < 40 * frs[j]['s']:
                eff[i] = (frs[j]['y'], frs[j]['s']); break
    for fi, f in enumerate(frs):
        if fi in eff: f = dict(f, y=eff[fi][0], s=eff[fi][1])
        if f['s'] < MIN_PT: continue
        if not (-2 <= f['x'] <= PW + 2 and -2 <= f['y'] <= PH + 2): continue   # 頁面外的片段（跨頁拆成單頁時，pypdf 會讀到被裁掉的另一半）
        t = f['t']
        if is_icon_font(f['f']):
            t = ''.join('{icon:%s}' % c for c in t.strip())
        elif glyph_prefix(f['f']):                                           # 符號字型（頁碼方框、圓圈編號）→ 圖片圖示代號（book.json glyph_icons）
            if not t.strip(): continue
            t = ' '.join(glyph_token(f['f'], frs[fi]['s'], t))
        bold = bool(re.search(r'SemiBold|Bold', f['f'])) or is_heading_font(f['f']); ital = 'Italic' in f['f']
        cont = False
        if lines and abs(lines[-1]['y'] - f['y']) < 1.0 and abs(lines[-1]['s'] - f['s']) < 3:
            L_ = lines[-1]; est = L_['x'] + 0.5 * L_['s'] * sum(len(a) for a, _, _ in L_['parts'])
            cont = (f['x'] >= L_['x'] - 0.5) and (f['x'] <= est + 2.5 * L_['s'])   # 往左跳或跳太遠＝另一欄
        if cont:
            lines[-1]['parts'].append((t, bold, ital)); lines[-1]['xm'] = max(lines[-1]['xm'], f['x'])
            if not (is_icon_font(f['f']) or glyph_prefix(f['f'])): lines[-1].setdefault('sz', []).append((len(t.strip()), f['s'], f['f']))
            sym = is_icon_font(f['f']) or glyph_prefix(f['f'])              # 圖示、符號片段不決定這一行的字型（代號字串較長，會把整行判成符號字型、和上一行斷開）
            if not sym and (len(t.strip()) > lines[-1]['flen'] or lines[-1].get('sym')):
                lines[-1]['font'] = f['f']; lines[-1]['flen'] = len(t.strip()); lines[-1]['sym'] = False
        else:
            sym = bool(is_icon_font(f['f']) or glyph_prefix(f['f']))
            lines.append(dict(x=f['x'], xm=f['x'], y=f['y'], s=f['s'], font=f['f'], flen=0 if sym else len(t.strip()), sym=sym, parts=[(t, bold, ital)],
                              sz=[] if sym else [(len(t.strip()), f['s'], f['f'])]))
    # 每行的字級、字型＝字數最多的文字片段（行首是小字地名〔小型大寫〕時，整行不會被當成小字行；圖示、符號片段不算）（2026-12-24 EUPoP）
    for l in lines:
        l.setdefault('sz', [])
    for l in lines:
        if l.get('sz'):
            n, s_, f_ = max(l['sz'], key=lambda z: z[0])
            n0 = sum(k for k, s2, f2 in l['sz'] if abs(s2 - s_) < 0.3 and f2.split('+')[-1].split('-')[0] == f_.split('+')[-1].split('-')[0])
            if l['s'] < s_ - 0.6: l['s'] = s_
            if not is_heading_font(l['font']) or is_heading_font(f_): l['font'] = f_
    # 去掉重複疊印（同位置同內容）
    ded = []
    for l in lines:
        txt = ''.join(t for t, _, _ in l['parts']).strip()
        if not txt: continue
        if ded and abs(ded[-1]['y'] - l['y']) < 0.5 and abs(ded[-1]['x'] - l['x']) < 0.5 and ded[-1]['txt'] == txt: continue
        l['txt'] = txt; ded.append(l)
    if HEADING_ICON_MERGE:                                                 # 標題同一行緊接的圖示（字級不同，上面會被分成另一行）併進標題：
        for h in [l for l in ded if is_heading_font(l['font'])]:          # 中文標題比英文短時，圖示才會跟著標題走（否則圖示留在原位、離中文很遠）
            last_t = h['parts'][-1][0].strip()
            for ic in [l for l in ded if l is not h and re.fullmatch(r'(?:\{icon:[^}]+\})+', l['txt'])]:
                if abs(ic['y'] - h['y']) < 0.45 * h['s'] and h['xm'] < ic['x'] <= h['xm'] + 0.75 * h['s'] * len(last_t) + 2.5 * h['s']:
                    h['parts'].append((' ' + ic['txt'], False, False)); h['xm'] = max(h['xm'], ic['x']); h['txt'] += ' ' + ic['txt']
                    ded.remove(ic)
    # 量每行在圖上的實際左右範圍（03_extent.py 會再用 PDF 逐字外框修正行尾）
    for l in ded:
        x0, yb = px(l['x'], l['y']); hpx = l['s'] * S
        r0, r1 = int(yb - 0.78 * hpx), int(yb + 0.26 * hpx)
        band = ink[max(0, r0):r1, :].any(axis=0)
        c = int(px(l['xm'], l['y'])[0]) + 2; last = c; gap = 0
        while c < band.shape[0] - 1:
            if band[c]: last = c; gap = 0
            else:
                gap += 1
                if gap > 0.9 * hpx: break
            c += 1
        last = min(last, int(x0 + 0.75 * hpx * len(l['txt'])) + 6)   # 寬度上限：避免沿框線延伸到別欄
        l['px'] = [int(x0) - 3, max(0, r0), last + 3, r1]
    # 行 → 段落：同字級、同字型族、行距 ≤1.45 倍字級、左緣接近（或置中對齊）
    blocks = []
    body_x = Counter(round(l['x']) for l in ded if abs(l['s'] - BODY_PT) < 0.3)   # 內文續行的左緣
    _bx = [x for x, n in body_x.items() if n >= 2]                      # 出現 2 次以上的行首中最左邊的（頁面下方整塊縮排的範例、註腳行數較多時，「最常見」會選錯）
    body_left = min(_bx) if _bx else None
    def at_indent(l):                                                     # 行首在「首行縮排」位置（內文左緣往右 1.2～4 字寬；整塊右移的範例框約 0.8 字寬，不算）
        return body_left is not None and 1.2 * l['s'] < l['x'] - body_left < 4 * l['s']
    for l in ded:
        b = blocks[-1] if blocks else None
        if b:
            pl = b['lines'][-1]
            same = abs(pl['s'] - l['s']) < 0.6 and (pl['font'].split('+')[-1].split('-')[0] == l['font'].split('+')[-1].split('-')[0])
            step = pl['y'] - l['y']
            xc_prev = (pl['px'][0] + pl['px'][2]) / 2; xc = (l['px'][0] + l['px'][2]) / 2
            aligned = abs(pl['x'] - l['x']) < 4 or abs(xc_prev - xc) < 12
            first = b['lines'][0]['parts'][0][0].strip()
            if re.fullmatch(r'(•|·|\d+\.|[a-z]\.)', first) and 0 < l['x'] - b['lines'][0]['x'] < 2.2 * l['s'] and abs(l['x'] - pl['x']) < 2.2 * l['s']: aligned = True   # 條列項目的縮排續行
            if not FIRST_INDENT_SPLIT and len(b['lines']) == 1 and 0.5 * l['s'] < pl['x'] - l['x'] < 2.5 * l['s'] \
                    and not re.match(r'(?:•|·|‧|\d{1,2}\.)\s', pl['txt']) and not re.match(r'(?:•|·|‧|▪|■|\d{1,2}\.)\s', l['txt']):
                aligned = True                                            # 首行縮排的段落：第一行縮排、第二行回到左緣（2026-12-24 EUPoP）
            new_item = False
            if SPLIT_NUMBERED and re.match(r'(?:•|·|\d{1,2}\.)\s', l['txt']) and abs(l['x'] - min(q['x'] for q in b['lines'])) < 4 and (   # 同一左緣的下一個編號步驟：各自成段
                    re.match(r'(?:•|·|\d{1,2}\.)\s', b['lines'][0]['txt']) or re.search(r'[.:!?)"”]$', pl['txt'])):            # （否則整串步驟併成一段，中文只能連續排）
                new_item = True
            if SPLIT_NUMBERED and re.match(r'(?:•|·|‧|▪)\s', l['txt']) and l['x'] >= min(q['x'] for q in b['lines']) - 4:
                new_item = True                                           # 縮排較深的子條列（「5. 圍城時：」底下的 •）也另起一段（2026-12-24 EUPoP）
            if FIRST_INDENT_SPLIT and abs(pl['x'] - l['x']) < 1 and at_indent(pl) and at_indent(l) and re.search(r'[.:!?)"”—…]$', pl['txt']):
                new_item = True                                           # 首行縮排分段的書：前一行是「一行的段落」（對白、問與答），這行是下一段的首行
            if same and 0 < step <= 1.45 * l['s'] and aligned and not new_item:
                b['lines'].append(l); continue
        blocks.append(dict(lines=[l]))
    out = []
    blocks = [b for b in blocks if not re.fullmatch(r'[\d\s,.x#/-]*', ''.join(l['txt'] for l in b['lines']))]   # 頁碼、插圖數字：保留原樣
    if GLYPH_ONLY_KEEP:                                                    # 只有符號字型代號的段落（插圖上的圓圈編號標記）：保留原圖
        blocks = [b for b in blocks if not re.fullmatch(r'(\s|\{[a-z]+\d+_\w+\})*', ''.join(l['txt'] for l in b['lines']))]
    for bi, b in enumerate(blocks):
        L = b['lines']
        xs0 = [l['px'][0] for l in L]; xs1 = [l['px'][2] for l in L]
        centred = len(L) > 1 and (max(xs0) - min(xs0) > 25) and (np.std([(a + c) / 2 for a, c in zip(xs0, xs1)]) < 10)
        if len(L) == 1 and is_heading_font(L[0]['font']): centred = None   # 標題：照原中心
        if re.fullmatch(r'(•|·|\d+\.|[a-z]\.)', L[0]['parts'][0][0].strip()): centred = False   # 條列：靠左
        en = ''
        for l in L:
            s = ''
            for t, bold, ital in l['parts']:
                t = t.replace('\n', ' ')
                if s and not s.endswith((' ', '\u00ad')) and t and not t.startswith((' ', ',', '.', ')', ':', ';', '-', '\u00ad')): s += ' '   # 斷字連字號常是獨立片段
                s += ('**' + t.strip() + '** ' if bold and not is_heading_font(l['font']) else t)
            s = re.sub(r'\s+', ' ', s).strip()
            if en.endswith('\u00ad'): en = en[:-1] + s                         # 軟連字號（InDesign 斷字）
            elif en.endswith('-') and not en.endswith(' -'): en = en[:-1] + s
            else: en = (en + ' ' + s).strip()
        en = en.replace('\u00ad', '')
        out.append(dict(id=f'{p}-{bi}', size=L[0]['s'], font=L[0]['font'].split('+')[-1], heading=is_heading_font(L[0]['font']),
                        align='center' if centred or centred is None else 'left',
                        bbox=[min(xs0), L[0]['px'][1], max(xs1), L[-1]['px'][3]], lines=[l['px'] for l in L], en=en))
    pages_out[p] = out
    with open(W(f'en_p{p}.txt'), 'w', encoding='utf-8') as fh:
        for b in out: fh.write(f"[{b['id']}] ({b['size']}{' H' if b['heading'] else ''}{' C' if b['align']=='center' else ''}) {b['en']}\n")
json.dump(pages_out, open(W('blocks.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print({p: len(v) for p, v in pages_out.items()}, 'blocks', sum(len(v) for v in pages_out.values()))
