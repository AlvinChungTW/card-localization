# -*- coding: utf-8 -*-
"""
03c_post_extent.py — 03 之後、04 之前的分段修正（選用；需要譯文 zh_[a-z].json，所以在翻譯之後跑）

03 每次都會重寫 blocks_v2.json，所以這些修正寫成程式、每次重跑 03 之後再跑一次：
  1) 隱藏文字：插圖用「圖片＋裁切遮罩」時，被裁掉、看不見的文字仍在 PDF 裡，位置可能正好壓在內文上。
     判斷：keep 段落的行範圍和「有譯文的段落」的行重疊（看得見的插圖文字不會壓在內文上）→ 從段落清單拿掉
     （不保留也不清除），並從 book.json 的 keep 移除。只有 1～2 個字元的 keep（裝飾字型的條列符號）不算。
  2) 行尾延伸：小型大寫標題、字距大的圖解標籤，03 常只量到第一個字（「Common Board Actions」只到 Common），
     中文被縮成兩行小字 → 每行延伸到 PDF 同一行（rawdict line）最後一個字元，遇到同一列另一段的行首就停在它前面 10px。
     只處理有譯文、不在 keep 的段落。斜放的標籤不要用（矩形會蓋到插圖）：放進 book.json 的 "no_extend"。
  3) 個別段落改屬性：book.json 的 "block_fix"：{段落id: {"align": "left", "heading": false, "font": "…"}}。
     例：原文一行（續行另成一段、譯文併入）被 02 判成置中、或行內步驟名用標題字型被判成標題 →
     中文會排成橫跨整頁的一長行，或變成粗體大字壓到上方標題（2026-12-23 深淵之中 3-38）。
usage: py 03c_post_extent.py          （在 book.json 所在資料夾執行，或設 BOOK_CONFIG）
"""
import json, glob, os
import pymupdf as fitz
from book import W, S, PDF, MIN_PT, CFG, CFG_PATH

B = json.load(open(W('blocks_v2.json'), encoding='utf-8'))
ZH = {}
for f in sorted(glob.glob(W('zh_[a-z].json'))): ZH.update(json.load(open(f, encoding='utf-8')))
if not ZH: raise SystemExit('還沒有譯文（zh_[a-z].json）：03c 要在翻譯之後、04 之前跑')
KEEP = set(CFG.get('keep', [])); NO_EXT = set(CFG.get('no_extend', [])); FIX = CFG.get('block_fix', {})
MERGED_OK = lambda i: i in ZH                                       # 有譯文（含併入的續行 ""）


def ov(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


# 1) 隱藏文字
hid = []
for p, bl in B.items():
    tr = [l for b in bl if MERGED_OK(b['id']) and b['id'] not in KEEP for l in b['lines']]
    for b in bl:
        if b['id'] in KEEP and len(b['en'].strip()) > 2 and any(ov(l, t) > 0 for l in b['lines'] for t in tr):
            hid.append(b['id'])
for p in B: B[p] = [b for b in B[p] if b['id'] not in hid]

# 2) 行尾延伸到 PDF 同一行最後一個字元
doc = fitz.open(PDF); ext = 0
for p in B:
    pls = []
    for blk in doc[int(p) - 1].get_text('rawdict')['blocks']:
        for l in blk.get('lines', []):
            cs = [c['bbox'] for sp in l['spans'] if sp['size'] >= MIN_PT for c in sp['chars'] if c['c'].strip()]
            if cs: pls.append([min(c[0] for c in cs) * S, min(c[1] for c in cs) * S, max(c[2] for c in cs) * S, max(c[3] for c in cs) * S])
    starts = [(l[0], l[1], l[3], b['id']) for b in B[p] for l in b['lines']]
    for b in B[p]:
        if not ZH.get(b['id']) or b['id'] in KEEP or b['id'] in NO_EXT: continue
        for l in b['lines']:
            h = l[3] - l[1]
            for pl in pls:
                if min(pl[3], l[3]) - max(pl[1], l[1]) > 0.5 * h and l[0] - 8 <= pl[0] <= l[2] + 5 and pl[2] > l[2] + 5:
                    cap = min([x0 - 10 for x0, y0, y1, i in starts if i != b['id'] and l[2] < x0 < pl[2] and min(y1, l[3]) - max(y0, l[1]) > 0.5 * h] or [pl[2]])
                    if cap > l[2] + 5: l[2] = int(round(cap)); ext += 1
        b['bbox'][2] = max(l[2] for l in b['lines'])

# 3) 個別段落改屬性
fixed = []
for p in B:
    for b in B[p]:
        if b['id'] in FIX:
            b.update(FIX[b['id']]); fixed.append(b['id'])
miss = [i for i in FIX if i not in fixed]

json.dump(B, open(W('blocks_v2.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
if hid:
    CFG['keep'] = [i for i in CFG.get('keep', []) if i not in hid]
    json.dump(CFG, open(CFG_PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('隱藏段落（拿掉）', hid, '| 行尾延伸', ext, '行 | block_fix', fixed, ('| 找不到 ' + str(miss)) if miss else '')
