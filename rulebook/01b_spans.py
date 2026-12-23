# -*- coding: utf-8 -*-
# 每頁用 PyMuPDF 一次抽出所有 span（含字色）→ <工作資料夾>/spans.json：{page: [[x0,y0,x1,y1(px), size, font, color, text], ...]}
# 每頁只抽一次（不要每行用 clip 重抽，會慢到逾時）。
import json, time, pymupdf
from book import PDF, W, S
t0 = time.time()
d = pymupdf.open(PDF)
out = {}
for i, pg in enumerate(d):
    L = []
    for blk in pg.get_text('dict')['blocks']:
        for l in blk.get('lines', []):
            for s in l['spans']:
                if s['text'].strip():
                    L.append([round(v * S, 1) for v in s['bbox']] + [round(s['size'], 1), s['font'], '%06x' % s['color'], s['text']])
    out[i + 1] = L; print(i + 1, len(L), round(time.time() - t0, 1), flush=True)
json.dump(out, open(W('spans.json'), 'w', encoding='utf-8'), ensure_ascii=False)
