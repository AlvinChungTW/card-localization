# -*- coding: utf-8 -*-
# 行的右端改用 PDF 逐字外框（PyMuPDF rawdict），不從圖上掃描（掃描會沿框線／插圖延伸）。
# 段落 id、分段、左端不變；只改每行右端與 bbox。→ <工作資料夾>/blocks_v2.json
# 從行首往右連續延伸（字距 ≤1.2 字高），行首是條列符號或編號（•、·、1.、a.）時第一個間距放寬到 2.5 字高。
# 行中夾圖片圖示（大間距）：間距被 PDF 裡的小圖片（高、寬都不到 2.5 字高，和這一行垂直重疊）蓋住時照樣延伸（2026-12-24 Space Base：
# 金幣、收入等句中圖示是圖片，舊版停在第一個圖示前，圖示後的英文不會被清掉）。其他情況仍可用 book.json 的 manual_line_end 手動補行尾。
import json, copy, re
import pymupdf as fitz
from book import W, S, PDF, MIN_PT, MANUAL_LINE_END, is_icon_font, glyph_prefix
B = json.load(open(W('blocks.json'), encoding='utf-8'))
doc = fitz.open(PDF)
out = copy.deepcopy(B); ch = []; miss = []
for p, bl in B.items():
    chars = []
    for b in doc[int(p) - 1].get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                if s['size'] < MIN_PT: continue
                sym = bool(is_icon_font(s['font']) or glyph_prefix(s['font']))     # 句中圖示、符號字型：字級常比內文大（EUPoP 14pt 對 9～10pt），不受字級差限制
                for c in s['chars']:
                    if c['c'].strip():
                        x0, y0, x1, y1 = [v * S for v in c['bbox']]; chars.append((x0, (y0 + y1) / 2, x1, s['size'], c['c'], sym))
    imgs = [[v * S for v in im['bbox']] for im in doc[int(p) - 1].get_image_info()]   # 句中圖片圖示的候選（下面再依字高篩）
    try:                                                                    # 句中的小型向量圖形（EUPoP 範例圖說括號裡的彩色箭頭環）也當成可跨過的圖示（2026-12-24）
        dr = [[v * S for v in d['rect']] for d in doc[int(p) - 1].get_drawings() if 0 < d['rect'].width < 40 and 0 < d['rect'].height < 30]
        for _ in range(4):                                                  # 虛線環由好幾段小線段組成：彼此相距 ≤6px 的先併成一個圖形
            mg = []
            for r in dr:
                q = next((m for m in mg if r[0] <= m[2] + 6 and r[2] >= m[0] - 6 and r[1] <= m[3] + 6 and r[3] >= m[1] - 6), None)
                if q: q[0], q[1], q[2], q[3] = min(q[0], r[0]), min(q[1], r[1]), max(q[2], r[2]), max(q[3], r[3])
                else: mg.append(list(r))
            dr = mg
        imgs += dr
    except Exception:
        pass
    for bi, b in enumerate(bl):
        hpx = b['size'] * S
        ics = sorted([list(r) for r in imgs if r[2] - r[0] < 2.5 * hpx and r[3] - r[1] < 2.5 * hpx])
        for _ in range(3):                                                  # 並排的圖示（雙箭頭＝兩張圖片）串成一組：間距 ≤0.4 字高、垂直重疊
            mg = []
            for r in ics:
                q = next((m for m in mg if r[0] <= m[2] + 0.4 * hpx and r[2] >= m[0] - 0.4 * hpx and min(r[3], m[3]) - max(r[1], m[1]) > 0.5 * min(r[3] - r[1], m[3] - m[1])), None)
                if q: q[0], q[1], q[2], q[3] = min(q[0], r[0]), min(q[1], r[1]), max(q[2], r[2]), max(q[3], r[3])
                else: mg.append(list(r))
            ics = mg
        for li, (x0, r0, x1, r1) in enumerate(b['lines']):
            row = sorted([c for c in chars if r0 <= c[1] <= r1 and c[0] >= x0 - 4 and (abs(c[3] - b['size']) < 3 or c[5])], key=lambda c: c[0])
            if not row or row[0][0] > x0 + 4 * hpx: miss.append((b['id'], li)); continue   # 首行縮排的行：行首常是空白片段，實際文字在 1～4 字高之後
            end = row[0][2]; lead = row[0][4]
            stop = min([ol[0] for o in bl if o is not b for ol in o['lines']                 # 同一列右邊別的段落（另一欄）的行首：延伸不可跨過去
                        if min(ol[3], r1) - max(ol[1], r0) > 0.3 * (r1 - r0) and ol[0] > x0 + hpx] + [10 ** 6])
            for k, c in enumerate(row[1:]):
                is_marker = re.fullmatch(r'[•·]|\d{1,2}\.|[a-z]\.', lead or '') is not None
                lim = 2.5 * hpx if is_marker else 1.2 * hpx
                if c[0] >= stop - 2: break
                if c[0] - end > lim:                                                       # 間距大：只有被句中圖片蓋住（圖片左右各差 ≤0.6 字高）才繼續
                    if not any(r[0] <= end + 0.6 * hpx and r[2] >= c[0] - 0.6 * hpx and min(r[3], r1) - max(r[1], r0) > 0.3 * (r1 - r0)
                               and r[0] < c[0] and r[2] > end for r in ics): break
                end = max(end, c[2])
                lead = (lead + c[4]) if (lead is not None and not is_marker and len(lead) < 3) else None
            nx1 = int(round(end)) + 3
            out[p][bi]['lines'][li][2] = nx1
            if abs(x1 - nx1) > 0.5 * hpx: ch.append((b['id'], li, x1, nx1, b['en'][:30]))
        out[p][bi]['bbox'][2] = max(l[2] for l in out[p][bi]['lines'])
for p, bl in out.items():
    for b in bl:
        for li, x1 in MANUAL_LINE_END.get(b['id'], {}).items():
            b['lines'][li][2] = x1; b['bbox'][2] = max(l[2] for l in b['lines'])
json.dump(out, open(W('blocks_v2.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print('changed > 0.5h:', len(ch), '| no chars found:', miss)
for c in ch: print(c)
