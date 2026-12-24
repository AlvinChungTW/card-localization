# -*- coding: utf-8 -*-
# 並排標籤：一個 PDF 片段裡的多個標籤（例：「Hit　Crit」），用 PDF span 的精確位置逐一對應 → <工作資料夾>/label_v2.json
# book.json 的 labels：{段落id: [[英文標籤, 中文標籤(, 選項)], …]}；中文用 '\n' 分多行。
#   選項（可省略）：{"color": "#25408f", "weight": "Bold"}，例：膠囊、色塊裡的名稱要用原本的字色與粗細。
#   英文寫成 "@3-10+3-11" 時，位置＝這幾個段落 bbox 的聯集。
# label_center 列出的段落置中（例：圖示下方的說明），其餘靠左。新書先設 {}，預覽看到黏在一起的標籤再加。
import json, re
import pymupdf as fitz
from book import W, S, PDF, LABELS, LABEL_CENTER
B = json.load(open(W('blocks_v2.json'), encoding='utf-8')); idx = {b['id']: b for bl in B.values() for b in bl}
DOC = fitz.open(PDF)
out = {}
for bid, pairs in LABELS.items():
    b = idx[bid]; p = int(bid.split('-')[0]); items = []
    spans = []
    for blk in DOC[p - 1].get_text('rawdict')['blocks']:
        for l in blk.get('lines', []):
            for sp in l['spans']:
                t = ' '.join(''.join(c['c'] for c in sp['chars']).replace('\xa0', ' ').split())   # PDF 常用不換行空格（NBSP）接數字和單字：比對前當一般空格（2026-12-23 深淵之中 2-8）
                if t: spans.append((t, [v * S for v in sp['bbox']], sp['size']))
    for pair in pairs:
        en, zh = pair[0], pair[1]; opt = pair[2] if len(pair) > 2 else {}   # 第三項（可省略）：{"color": "#hex", "weight": "Bold"}
        if en.startswith('@'):
            ids = en[1:].split('+'); bb = [idx[i]['bbox'] for i in ids]
            r = [min(x[0] for x in bb), min(x[1] for x in bb), max(x[2] for x in bb), max(x[3] for x in bb)]
        else:
            nth = None
            m_ = re.fullmatch(r'(.*)#(\d+)', en)
            if m_: en, nth = m_.group(1), int(m_.group(2))           # 「5#2」：同一列由左數第 2 個（表格中同一列重複的數字）（2026-12-24）
            enn = ' '.join(en.replace('\xa0', ' ').split())
            c = [s for s in spans if s[0] == enn and abs(s[2] - b['size']) < 0.6]
            if nth and c:
                bx_ = (b['bbox'][1] + b['bbox'][3]) / 2
                row = min(round(abs((s[1][1] + s[1][3]) / 2 - bx_) / 10) for s in c)
                c = sorted([s for s in c if round(abs((s[1][1] + s[1][3]) / 2 - bx_) / 10) == row], key=lambda s: s[1][0])
                c = [c[min(nth, len(c)) - 1]]
            if not c: print('NOT FOUND', bid, en); continue
            bx = (b['bbox'][1] + b['bbox'][3]) / 2
            # 同一列有同名標籤（左右兩欄的表頭，例：兩欄都有 Type／Number）：優先取在本段左緣右側、離本段最近的（2026-12-22）
            right = [s for s in c if s[1][0] >= b['bbox'][0] - 5]
            if right: c = right
            r = min(c, key=lambda s: (round(abs((s[1][1] + s[1][3]) / 2 - bx) / 10), abs(s[1][0] - b['bbox'][0])))[1]
        items.append(dict(text=zh, rect=[int(round(v)) for v in r], align='center' if bid in LABEL_CENTER else 'left', **opt))
    out[bid] = dict(page=p, size=b['size'], items=items, src=[i for i in pairs[0][0][1:].split('+')] if pairs[0][0].startswith('@') else [bid])
    print(bid, [(i['text'].replace('\n', '/'), i['rect']) for i in items])
json.dump(out, open(W('label_v2.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
