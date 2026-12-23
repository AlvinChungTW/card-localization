# -*- coding: utf-8 -*-
# 規則書流程第 1 步：抽出每頁的文字片段（文字、基線位置、字級、字型）→ <工作資料夾>/frags.json
# 座標是 PDF 點（y 向上）；02_blocks.py 換算成頁面像素：px = (x·S, (頁高pt − y)·S)，S = 頁寬px / 頁寬pt。
# 抽字引擎（book.json 的 frags_engine）：
#   "pypdf"（預設）：visitor 取每個文字輸出片段。
#   "pymupdf"：每個 span 一個片段。**PDF 頁面是用裁切／內嵌另一頁做出來的（例：把對開跨頁拆成單頁）時要用這個**：
#              pypdf 不套用內嵌頁的位移與裁切，會讀到被裁掉的另一半、座標也錯。
# usage: py 01_extract_frags.py      （在 book.json 所在資料夾執行，或設定 BOOK_CONFIG）
import json
from book import PDF, W, CFG, PH

engine = CFG.get('frags_engine', 'pypdf')
out = []
if engine == 'pymupdf':
    import pymupdf
    for page in pymupdf.open(PDF):
        frags = []
        for b in page.get_text('dict')['blocks']:
            for l in b.get('lines', []):
                for s in l['spans']:
                    if not s['text'].strip(): continue
                    ox, oy = s['origin']                                    # 基線起點（y 向下）
                    frags.append(dict(t=s['text'], x=round(ox, 1), y=round(PH - oy, 1), s=round(s['size'], 1), f=s['font']))
        out.append(frags)
else:
    from pypdf import PdfReader
    for page in PdfReader(PDF).pages:
        frags = []
        def vis(text, cm, tm, fd, fs):
            if not text.strip(): return
            a, b, c, d, e, f = tm; A, B, C, D, E, F = cm
            x = e * A + f * C + E; y = e * B + f * D + F                      # 實際位置＝tm × cm
            size = fs * (abs(d) if d else 1) * (abs(D) if D else 1)
            fn = fd.get('/BaseFont', '') if fd else ''
            frags.append(dict(t=text, x=round(x, 1), y=round(y, 1), s=round(size, 1), f=str(fn)))
        page.extract_text(visitor_text=vis)
        out.append(frags)
json.dump(out, open(W('frags.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print(engine, [len(p) for p in out])
