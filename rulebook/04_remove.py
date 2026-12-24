# -*- coding: utf-8 -*-
# 規則書去英文：每段文字的行範圍內（blocks_v2.json，PDF 逐字範圍），找出與局部背景差異大的筆畫（深字或淺字都抓），
# 用「低頻明暗＋同列紋路」（scripts/boxfill.py）重建背景。標題（框內、色條上的字）用左右底色逐列內插。
# 清完再逐個 PDF 字元檢查「筆畫是否還在」，還在就補清（並排標籤的第 2、3 個標籤最常漏）。
# 輸出 <工作資料夾>/pages_rm2/page_N.png 與 chk/mask2_pN.jpg（紅色＝清除範圍）。
# usage: py 04_remove.py [頁碼…]   （頁數多時分組平行跑，各自輸出 residue_log_<頁碼>.json）
import json, sys, os, re
import pymupdf as fitz
import numpy as np, cv2
from book import W, S, PDF, MIN_PT, BODY_PT, KEEP, PROTECT, EXTRA_CLEAR, CFG, is_icon_font, glyph_prefix
HEADING_FILL = CFG.get('heading_fill', 'rowinterp')   # 標題清除方式：rowinterp（色條、膠囊框上的標題）／boxfill（標題直接壓在有紋理的背景上，例：星空）
HEADING_FILL_ID = CFG.get('heading_fill_by_id', {})   # 段落 id → rowinterp／boxfill／inpaint：個別標題另外指定（同一本書色條標題用逐列內插、封面插圖上的大標題用 inpaint）
from boxfill import boxfill
DOC = fitz.open(PDF)
B = json.load(open(W('blocks_v2.json'), encoding='utf-8'))
NORM = lambda s: re.sub(r'\s+', ' ', re.sub(r'\*\*|\{icon:[^}]*\}', ' ', s)).strip()
def imread(p): return cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
def imwrite(p, im): cv2.imencode(os.path.splitext(p)[1], im)[1].tofile(p)
pages = [int(a) for a in sys.argv[1:]] or [int(p) for p in B]
os.makedirs(W('pages_rm2'), exist_ok=True); os.makedirs(W('chk'), exist_ok=True)
RES_LOG = []
def clear_icon_boxes(out, boxes, ink=None, avoid=()):
    """整塊清除的圖示（extra_clear）：boxfill 會把和底色差太多的像素當框線保留 → 改用左右底色逐列內插確實清掉。
    ink（原圖的筆畫遮罩）：左右取樣跳過筆畫與其他圖示框，只取乾淨背景（各往外找到 14 個像素、最遠 80px）。
    舊版直接取緊鄰的 14px：圖示緊貼標題字母（「INCOME {收入}」）或破折號時，取到深色字母，拉出一條灰帶（2026-12-24 Space Base）"""
    if not boxes: return out
    H_, W_ = out.shape[:2]
    bad = np.zeros((H_, W_), bool) if ink is None else cv2.dilate(ink.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    for (ex0, ey0, ex1, ey1) in list(boxes) + list(avoid): bad[max(0, ey0):ey1, max(0, ex0):ex1] = True   # avoid：標題的行框（字母的反鋸齒邊緣也不取）
    o = out.astype(np.float32)
    for (ex0, ey0, ex1, ey1) in boxes:
        tt = np.linspace(0, 1, ex1 - ex0 + 2)[1:-1][:, None]
        for rr in range(max(0, ey0), min(H_, ey1)):
            def side(xs):
                xs = [x for x in xs if 0 <= x < W_ and not bad[rr, x]][:14]
                return np.median(o[rr, xs], axis=0) if len(xs) >= 3 else None
            lv = side(range(ex0 - 1, ex0 - 81, -1)); rv = side(range(ex1, ex1 + 80))
            if lv is None: lv = rv if rv is not None else np.median(o[rr, max(0, ex0 - 14):ex0], axis=0)
            if rv is None: rv = lv
            o[rr, ex0:ex1] = lv * (1 - tt) + rv * tt
    return np.clip(o, 0, 255).round().astype(np.uint8)
for p in pages:
    img = imread(W('pages_orig', f'page_{p}.png'))
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.int16)
    bg = cv2.medianBlur(g.astype(np.uint8), 41).astype(np.int16)
    ink = (np.abs(g - bg) > 30).astype(np.uint8)
    hline = cv2.morphologyEx((np.abs(g - bg) > 40).astype(np.uint8), cv2.MORPH_OPEN, np.ones((1, 121), np.uint8)) > 0   # 長水平線（分隔線、框線）：殘字補清時不算筆畫
    out = img.copy(); allm = np.zeros(g.shape, bool)
    ICR = []                                                              # 句中圖示字元的外框（圖示比文字行高，行矩形蓋不到上下緣）
    for blk in DOC[p - 1].get_text('rawdict')['blocks']:
        for l in blk.get('lines', []):
            for sp in l['spans']:
                if not is_icon_font(sp['font']) or sp['size'] < MIN_PT: continue
                for c in sp['chars']:
                    x0, y0, x1, y1 = [int(round(v * S)) for v in c['bbox']]; ICR.append((x0, y0, x1, y1))
    for b in B[str(p)]:
        if b['id'] in KEEP or re.fullmatch(r'(\s|\{icon:[^}]*\}|\*)*', b['en']): continue   # 保留段落、只有圖示（圖示說明區）：不碰
        M = np.zeros(g.shape, np.uint8)
        up = 10 if (b['heading'] and HEADING_FILL_ID.get(b['id'], HEADING_FILL) in ('boxfill', 'inpaint')) else 3      # 標題字母可能比 PDF 行高還高
        for (x0, y0, x1, y1) in b['lines']:
            M[max(0, y0 - up):y1 + 4, max(0, x0 - 4):x1 + 5] = 1
        bx0_, by0_, bx1_, by1_ = b['bbox']; ICB = []
        for (x0, y0, x1, y1) in ICR:
            if x1 > bx0_ - 10 and x0 < bx1_ + 10 and y1 > by0_ - 10 and y0 < by1_ + 10:
                M[max(0, y0 - 6):y1 + 7, max(0, x0 - 6):x1 + 7] = 1; ICB.append((x0, y0, x1, y1))
        hd = b['heading'] or b['size'] >= max(12, BODY_PT + 1.5)   # 比內文大的字（標題類）用逐列內插；內文用 boxfill（保留紙紋、星空紋理）
        if hd:   # 標題：字的最小矩形，左右兩側框內底色逐列內插（不碰上下框線）
            for (ex0, ey0, ex1, ey1) in EXTRA_CLEAR.get(b['id'], []): allm[ey0:ey1, ex0:ex1] = True
            out = clear_icon_boxes(out, EXTRA_CLEAR.get(b['id'], []), ink, b['lines'])   # 標題旁的句中圖片圖示（「CREDITS {金幣}」）先清：舊版標題分支直接 continue，圖示留在原處；
                                                                         # 而且要在標題內插之前清，否則右側取樣會取到圖示的顏色，拉出一條色帶（2026-12-24 Space Base）
            for (x0, y0, x1, y1) in b['lines']:
                Y0, Y1 = (max(0, y0 - 10), min(g.shape[0], y1 + 6)) if b['heading'] else (y0, y1)   # 標題上下多看幾列：有些標題字型的字母比 PDF 行高還高（字頂會殘留一排短線）
                band = (np.abs(g[Y0:Y1, x0:x1] - bg[Y0:Y1, x0:x1]) > 40)
                tr_ = np.count_nonzero(np.diff(band.astype(np.int8), axis=1), axis=1)
                line_rows = (band.mean(axis=1) > 0.6) & (tr_ < 6); band[line_rows] = False   # 只有一段連續的整列＝框線、白線、標題下的分隔線
                rows = np.nonzero(band.sum(axis=1) > 2)[0]
                if len(rows):                                          # 只取最大的連續字列
                    runs = np.split(rows, np.nonzero(np.diff(rows) > 3)[0] + 1); run = max(runs, key=len)
                    keep = np.zeros(band.shape[0], bool); keep[run[0]:run[-1] + 1] = True; band[~keep] = False
                ys, xs = np.nonzero(band)
                if len(xs) < 20: continue
                rx0, rx1 = x0 + xs.min() - 5, x0 + xs.max() + 5
                ry0, ry1 = Y0 + ys.min() - 3, Y0 + ys.max() + 3
                lr = np.nonzero(line_rows)[0] + Y0                      # 不碰緊貼字母的框線／分隔線
                ry1 = min([ry1] + [int(r) - 1 for r in lr if r > Y0 + ys.max()])
                ry0 = max([ry0] + [int(r) + 1 for r in lr if r < Y0 + ys.min()])
                hf = HEADING_FILL_ID.get(b['id'], HEADING_FILL)
                if hf == 'inpaint':                                     # 只補字母形狀（Telea）：標題壓在插圖上（封面城市、風景），逐列內插、boxfill 都會拉出橫紋方塊
                    mh = np.zeros(g.shape, np.uint8); kr = band.copy(); kr[:max(0, ry0 - Y0)] = False; kr[ry1 - Y0 + 1:] = False
                    mh[Y0:Y1, x0:x1] = kr
                    mh = cv2.dilate(mh, np.ones((9, 9), np.uint8)); mh[cv2.dilate(hline.astype(np.uint8), np.ones((3, 1), np.uint8)) > 0] = 0
                    P_ = 40; cy0, cx0 = max(0, ry0 - P_), max(0, rx0 - P_); cy1, cx1 = min(g.shape[0], ry1 + P_), min(g.shape[1], rx1 + P_)
                    out[cy0:cy1, cx0:cx1] = cv2.inpaint(out[cy0:cy1, cx0:cx1], mh[cy0:cy1, cx0:cx1], 10, cv2.INPAINT_TELEA)
                    allm |= mh > 0; continue
                if hf == 'boxfill':                                     # 整個字的矩形用 boxfill 補（複製左右同列的背景紋理，例：星空）；框線列不碰
                    mh = np.zeros(g.shape, bool); mh[ry0:ry1 + 1, rx0:rx1 + 1] = True
                    mh &= ~cv2.dilate(hline.astype(np.uint8), np.ones((3, 1), np.uint8)).astype(bool)
                    P_ = 60; out = boxfill(out, mh, max(0, rx0 - P_), max(0, ry0 - P_), min(g.shape[1], rx1 + P_), min(g.shape[0], ry1 + P_), inset=0)
                    allm |= mh; continue
                o = out.astype(np.float32); seg = 18
                tt = np.linspace(0, 1, rx1 - rx0 + 3)[1:-1][:, None]
                for rr in range(ry0, ry1 + 1):
                    lv = np.median(o[rr, rx0 - seg:rx0 - 2], axis=0); rv = np.median(o[rr, rx1 + 3:rx1 + seg + 1], axis=0)
                    o[rr, rx0:rx1 + 1] = lv * (1 - tt) + rv * tt
                out = np.clip(o, 0, 255).round().astype(np.uint8); allm[ry0:ry1 + 1, rx0:rx1 + 1] = True
            continue
        ink_ = (np.abs(g - bg) > (16 if hd else 24)).astype(np.uint8)
        m = (ink_ & M) > 0
        m = cv2.dilate(m.astype(np.uint8), np.ones((9, 9) if hd else (7, 7), np.uint8)) > 0
        m &= cv2.dilate(M, np.ones((5, 5), np.uint8)) > 0
        m &= ~cv2.dilate(hline.astype(np.uint8), np.ones((3, 1), np.uint8)).astype(bool)   # 標題下的分隔線、框線不清
        for (x0, y0, x1, y1) in ICB: m[max(0, y0 - 4):y1 + 5, max(0, x0 - 4):x1 + 5] = True
        for (x0, y0, x1, y1) in EXTRA_CLEAR.get(b['id'], []): m[y0:y1, x0:x1] = True   # 大圖示：中心不算「字」（局部背景被圖示拉暗），整個外框都要重建
        if not m.any(): continue
        bx0, by0, bx1, by1 = b['bbox']; P = 30
        zx0, zy0 = max(0, bx0 - P), max(0, by0 - P); zx1, zy1 = min(g.shape[1], bx1 + P), min(g.shape[0], by1 + P)
        out = boxfill(out, m, zx0, zy0, zx1, zy1, inset=0)
        out = clear_icon_boxes(out, EXTRA_CLEAR.get(b['id'], []), ink)
        allm |= m
    # 殘字補清：PDF 逐字外框中，還沒被上面清除範圍蓋到的英文字（並排標籤的第 2、3 個標籤等）
    res = np.zeros(g.shape, np.uint8); nres = 0
    EN = [NORM(b['en']) for b in B[str(p)] if b['id'] not in KEEP]   # 只補清「有翻譯的段落」裡的字
    for blk in DOC[p - 1].get_text('rawdict')['blocks']:
        for l in blk.get('lines', []):
            for sp in l['spans']:
                t = ''.join(c['c'] for c in sp['chars'])
                if sp['size'] < MIN_PT or is_icon_font(sp['font']) or glyph_prefix(sp['font']) or not re.search('[A-Za-z]', t): continue   # 符號字型（圓圈編號）的單一字母幾乎出現在任何英文裡，會把插圖上的編號當殘字清掉（2026-12-24）
                tn = NORM(t)
                if not any(tn in e for e in EN): continue
                bx = [v * S for v in sp['bbox']]
                if any(min(bx[2], k['bbox'][2]) > max(bx[0], k['bbox'][0]) and min(bx[3], k['bbox'][3]) > max(bx[1], k['bbox'][1])
                       for k in B[str(p)] if k['id'] in KEEP): continue            # 落在保留段落上
                for c in sp['chars']:
                    if not c['c'].strip(): continue
                    x0, y0, x1, y1 = [int(round(v * S)) for v in c['bbox']]
                    if y1 <= y0 or x1 <= x0: continue
                    ik = (np.abs(g[y0:y1, x0:x1] - bg[y0:y1, x0:x1]) > 40) & ~hline[y0:y1, x0:x1]   # 這個字的筆畫（不含穿過字元框的分隔線）
                    if ik.sum() < 6: continue
                    still = (np.abs(out[y0:y1, x0:x1].astype(np.int16) - img[y0:y1, x0:x1].astype(np.int16)).max(axis=2) < 12) & ik
                    if still.sum() < 0.5 * ik.sum(): continue                      # 筆畫大多已清掉
                    res[max(0, y0 - 2):y1 + 3, max(0, x0 - 2):x1 + 3] = 1; nres += 1; RES_LOG.append((p, c['c'], x0, y0, tn[:30]))
    if nres:
        m = (((np.abs(g - bg) > 24) & ~hline).astype(np.uint8) & res) > 0
        m = cv2.dilate(m.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
        m &= cv2.dilate(res, np.ones((5, 5), np.uint8)) > 0
        m &= ~cv2.dilate(hline.astype(np.uint8), np.ones((3, 1), np.uint8)).astype(bool)
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats(cv2.dilate(m.astype(np.uint8), np.ones((25, 25), np.uint8)))
        for i in range(1, n_):
            x, y, w, h, _a = st_[i]
            zx0, zy0 = max(0, x - 30), max(0, y - 30); zx1, zy1 = min(g.shape[1], x + w + 30), min(g.shape[0], y + h + 30)
            mm = np.zeros_like(m); mm[y:y + h, x:x + w] = m[y:y + h, x:x + w]
            out = boxfill(out, mm, zx0, zy0, zx1, zy1, inset=0)
        allm |= m
    print('page', p, 'residue chars', nres, flush=True)
    for (px0, py0, px1, py1) in PROTECT.get(p, []): out[py0:py1, px0:px1] = img[py0:py1, px0:px1]   # 插圖保護區：還原原圖
    imwrite(W('pages_rm2', f'page_{p}.png'), out)
    vis = img.copy(); vis[allm] = (0, 0, 255)
    imwrite(W('chk', f'mask2_p{p}.jpg'), cv2.resize(np.hstack([vis, out]), None, fx=0.3, fy=0.3, interpolation=cv2.INTER_AREA))
    print('page', p, 'mask px', int(allm.sum()))

json.dump(RES_LOG, open(W('residue_log%s.json' % ('_' + '_'.join(sys.argv[1:]) if sys.argv[1:] else '')), 'w', encoding='utf-8'), ensure_ascii=False)   # 平行跑時每個程序各存一份
