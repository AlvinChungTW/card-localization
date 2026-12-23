# -*- coding: utf-8 -*-
# 行的右端改用 PDF 逐字外框（PyMuPDF rawdict），不從圖上掃描（掃描會沿框線／插圖延伸）。
# 段落 id、分段、左端不變；只改每行右端與 bbox。→ <工作資料夾>/blocks_v2.json
# 從行首往右連續延伸（字距 ≤1.2 字高），行首是條列符號或編號（•、·、1.、a.）時第一個間距放寬到 2.5 字高。
# 行中夾圖片圖示（大間距）時，延伸會停在圖示前：在 book.json 的 manual_line_end 手動補行尾。
import json, copy, re
import pymupdf as fitz
from book import W, S, PDF, MIN_PT, MANUAL_LINE_END
B = json.load(open(W('blocks.json'), encoding='utf-8'))
doc = fitz.open(PDF)
out = copy.deepcopy(B); ch = []; miss = []
for p, bl in B.items():
    chars = []
    for b in doc[int(p) - 1].get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                if s['size'] < MIN_PT: continue
                for c in s['chars']:
                    if c['c'].strip():
                        x0, y0, x1, y1 = [v * S for v in c['bbox']]; chars.append((x0, (y0 + y1) / 2, x1, s['size'], c['c']))
    for bi, b in enumerate(bl):
        hpx = b['size'] * S
        for li, (x0, r0, x1, r1) in enumerate(b['lines']):
            row = sorted([c for c in chars if r0 <= c[1] <= r1 and c[0] >= x0 - 4 and abs(c[3] - b['size']) < 3], key=lambda c: c[0])
            if not row or row[0][0] > x0 + hpx: miss.append((b['id'], li)); continue
            end = row[0][2]; lead = row[0][4]
            stop = min([ol[0] for o in bl if o is not b for ol in o['lines']                 # 同一列右邊別的段落（另一欄）的行首：延伸不可跨過去
                        if min(ol[3], r1) - max(ol[1], r0) > 0.3 * (r1 - r0) and ol[0] > x0 + hpx] + [10 ** 6])
            for k, c in enumerate(row[1:]):
                is_marker = re.fullmatch(r'[•·]|\d{1,2}\.|[a-z]\.', lead or '') is not None
                lim = 2.5 * hpx if is_marker else 1.2 * hpx
                if c[0] - end > lim or c[0] >= stop - 2: break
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
