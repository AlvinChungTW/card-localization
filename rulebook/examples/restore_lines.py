# -*- coding: utf-8 -*-
"""
範例（04 之後選用）：表格格線、框線還原。04 清字時會啃掉穿過文字列的格線（垂直線沒有保護、短於 121px 的水平線也沒有）。
從原圖找出長的水平／垂直深色直線（形態學開運算，長度 ≥ 60px），去英文圖上這些像素被改動過就還原原圖。
（2026-12-24 歐陸風雲規則書：表格格線）

**大字的筆畫也是長直線**：42pt 標題「RULES」的直筆畫高 100px 以上，第一版把它們當格線還原，
清完的標題只剩一排直槓，和中文疊在一起。所以「整條直線都落在要翻譯的文字字元框內」的不還原：
字母筆畫不會超出自己的字元框，格線、色條邊線一定會延伸到字外（色條上下緣也在大字的字元框內，不能只看「有沒有碰到字元框」）。

usage: py restore_lines.py [頁碼…]     在 book.json 所在資料夾執行（或設 BOOK_CONFIG）
book.json 選用：underline_clear {段落 id: [[x0,y0,x1,y1]]}＝刻意清掉的底線（強調改粗體），不還原。
→ 直接改 <工作資料夾>/pages_rm2/page_N.png，印出每頁還原的像素數與略過的字母筆畫數。改之前先備份 pages_rm2；改完重跑 06 驗收。
"""
import sys, os, json, glob
import numpy as np, cv2
import pymupdf as fitz
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # rulebook/（book.py）
from book import W, S, PDF, CFG, KEEP
from imgio import imread, imwrite

B = json.load(open(W('blocks_v2.json'), encoding='utf-8'))
ZH = {}
for f in sorted(glob.glob(W('zh_[a-z].json'))): ZH.update(json.load(open(f, encoding='utf-8')))
UL = {}
for k, v in (CFG.get('underline_clear') or CFG.get('_underline_clear') or {}).items(): UL.setdefault(k.split('-')[0], []).extend(v)
DOC = fitz.open(PDF)
pages = sys.argv[1:] or [str(i) for i in range(1, len(DOC) + 1)]


def char_boxes(p, shape):
    """要翻譯的段落（有譯文、不在 keep）裡每個字元的外框（外擴 2px）"""
    rects = [l for b in B.get(p, []) if b['id'] in ZH and b['id'] not in KEEP for l in b['lines']]
    m = np.zeros(shape, bool)
    for blk in DOC[int(p) - 1].get_text('rawdict')['blocks']:
        for l in blk.get('lines', []):
            for sp in l['spans']:
                for c in sp['chars']:
                    if not c['c'].strip(): continue
                    x0, y0, x1, y1 = [int(round(t * S)) for t in c['bbox']]; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                    if any(r[0] - 4 <= cx <= r[2] + 4 and r[1] - 4 <= cy <= r[3] + 4 for r in rects):
                        m[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2] = True
    return m


for p in pages:
    o = imread(W('pages_orig', f'page_{p}.png')); r = imread(W('pages_rm2', f'page_{p}.png'))
    g = o.min(2).astype(np.int16); bg = cv2.medianBlur(o, 41).min(2).astype(np.int16)
    dark = ((bg - g) > 45).astype(np.uint8)
    v = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((60, 1), np.uint8))
    h = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((1, 60), np.uint8))
    lines = ((v | h) > 0).astype(np.uint8)
    cb = char_boxes(p, g.shape); skipped = 0
    n, lab = cv2.connectedComponents(lines, connectivity=8)
    for i in range(1, n):                                              # 整條都在字元框內＝字母筆畫
        comp = lab == i
        if cb[comp].all(): lines[comp] = 0; skipped += 1
    lines = cv2.dilate(lines, np.ones((3, 3), np.uint8)) > 0
    for x0, y0, x1, y1 in UL.get(p, []): lines[y0 - 2:y1 + 2, x0 - 2:x1 + 2] = False
    changed = np.abs(o.astype(np.int16) - r.astype(np.int16)).max(2) > 0
    fix = lines & changed
    if fix.any():
        r[fix] = o[fix]; imwrite(W('pages_rm2', f'page_{p}.png'), r)
    print(p, int(fix.sum()), 'skip', skipped, end=' | ')
print()
