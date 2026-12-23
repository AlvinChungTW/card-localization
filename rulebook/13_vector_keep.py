# -*- coding: utf-8 -*-
# 保留英文的字（不翻譯的地名、製作人員、卡圖上的小字…）在成品 PDF 裡換回原書的向量文字。
# 成品 PDF 每頁是點陣圖（約 265～330 dpi），細體字的筆畫只有 1～2px，放大看會變淡、發虛；原書是向量文字，放大也清楚。
#
# 要保留的 span：不在已翻譯段落（英文已清掉）的行矩形內、不碰中文排字、去英文底圖在這個範圍和原圖完全相同。
# 做法（一定要這樣，閱讀器才不會卡）：
#   先做一份「只剩要保留的文字」的原書副本：整頁塗銷所有圖片、圖形（文字不動），再塗銷不保留的文字；
#   成品每頁只疊一次這一頁（show_pdf_page 整頁）。
#   ✗ 不可對每個 span 各疊一次原書頁面（clip）：每次都會帶入整頁原書內容與圖片，閱讀器換頁要重畫幾百次，
#     16 頁的書每頁繪製 3～15 秒、開檔一直轉圈（2026-12-11 使用者回報）。
# 最後驗證：每頁繪製時間、和原成品的差異只在保留文字的範圍內。
# usage（在 book.json 所在資料夾執行）: py 13_vector_keep.py <成品.pdf> <輸出.pdf>
import sys, json, glob, time, os
import numpy as np, cv2
import pymupdf as fitz
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from book import W, S, PDF, KEEP
args = [a for a in sys.argv[1:] if not a.startswith('--')]
src_out, dst = args[0], args[1]
ZR = None                                                                      # --zh-rects=<json>：{頁: [[x0,y0,x1,y1]…]}（px），從 XCF 文字圖層讀出的中文範圍
for a in sys.argv[1:]:                                                         #   只改了部分頁面、其他頁沿用舊版排法時用（plan_v2.json 不是成品的排法）
    if a.startswith('--zh-rects='): ZR = json.load(open(a.split('=', 1)[1], encoding='utf-8'))
B = json.load(open(W('blocks_v2.json'), encoding='utf-8'))
ZH = json.load(open(W('zh_v2.json'), encoding='utf-8'))
MERGED = {k for f in glob.glob(W('zh_[a-z].json')) for k, v in json.load(open(f, encoding='utf-8')).items() if v == ''}
PLAN = json.load(open(W('plan_v2.json'), encoding='utf-8')) if ZR is None else {}
def ov(a, b, m=0):
    return min(a[2], b[2]) + m > max(a[0], b[0]) and min(a[3], b[3]) + m > max(a[1], b[1])
src = fitz.open(PDF); txt = fitz.open(PDF); out = fitz.open(src_out)
assert len(src) == len(out), '頁數不同'
keep_rects = {}; total = 0; TXT = {}                                           # --list：列出每頁換回的文字
for pi in range(len(src)):
    p = pi + 1; sp = src[pi]
    removed = [l for b in B.get(str(p), []) if (b['id'] in ZH or b['id'] in MERGED) and b['id'] not in KEEP for l in b['lines']]
    zh_rects = []
    for v in PLAN.values():
        if v['page'] != p: continue
        for it in v['items']:
            s_ = max([s['size'] for s in it['segs'] if s['type'] == 'text'] or [30]); w = sum(len(s.get('text', '')) for s in it['segs']) * s_
            x0 = it.get('x0', it['cx'] - w / 2); zh_rects.append([x0, it['cy'] - 0.7 * s_, x0 + w, it['cy'] + 0.7 * s_])
    if ZR is not None: zh_rects = ZR.get(str(p), [])
    po = cv2.imdecode(np.fromfile(W('pages_orig', f'page_{p}.png'), np.uint8), cv2.IMREAD_COLOR)
    pr = cv2.imdecode(np.fromfile(W('pages_rm2', f'page_{p}.png'), np.uint8), cv2.IMREAD_COLOR)
    keep, drop = [], []
    for blk in sp.get_text('dict')['blocks']:
        for l in blk.get('lines', []):
            for s in l['spans']:
                if not s['text'].strip(): continue
                r = fitz.Rect(s['bbox']); px = [r.x0 * S, r.y0 * S, r.x1 * S, r.y1 * S]
                ok = not any(ov(px, q) for q in removed) and not any(ov(px, q, 6) for q in zh_rects)
                if ok:
                    a, b_, c, d = [int(round(v)) for v in px]; a, b_ = max(0, a), max(0, b_)
                    ok = not (np.abs(po[b_:d, a:c].astype(int) - pr[b_:d, a:c].astype(int)) > 6).any()
                (keep if ok else drop).append(r); TXT[id(r)] = s['text']
    keep_rects[pi] = (keep, drop)
def build(keep_rects):
    txt = fitz.open(PDF); out = fitz.open(src_out)
    for pi, (keep, drop) in keep_rects.items():
        tp = txt[pi]
        tp.add_redact_annot(tp.rect)                                           # 1) 圖片、圖形全部拿掉，文字不動
        tp.apply_redactions(images=fitz.PDF_REDACT_IMAGE_REMOVE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED, text=fitz.PDF_REDACT_TEXT_NONE)
        if not keep: continue
        for r in drop: tp.add_redact_annot(r)                                  # 2) 不保留的文字拿掉
        if drop: tp.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE, text=fitz.PDF_REDACT_TEXT_REMOVE)
    txt = fitz.open('pdf', txt.tobytes(garbage=4, deflate=True))               # 塗銷後要存檔重開，才能疊到別的檔案
    for pi, (keep, drop) in keep_rects.items():
        if not keep: continue
        op = out[pi]; op.show_pdf_page(op.rect, txt, pi)                       # 3) 每頁只疊一次
        k = op.rect.width / src[pi].rect.width; H = op.rect.height              # 4) 疊上的文字層只在保留範圍內顯示（裁切路徑＝各 span 外框聯集）：
        clip = ' '.join('%.2f %.2f %.2f %.2f re' % ((r.x0 - 1) * k, H - (r.y1 + 1) * k, (r.width + 2) * k, (r.height + 2) * k) for r in keep)
        xr = op.get_contents()[-1]; s_ = out.xref_stream(xr).decode('latin-1')  #    塗銷對倒排、旋轉的字可能失效，裁切保證範圍外不會多出任何東西
        i_ = s_.rfind(' q /fzFrm')
        if i_ < 0: raise SystemExit('找不到疊加指令：p%d' % (pi + 1))
        out.update_stream(xr, (s_[:i_] + ' q ' + clip + ' W n' + s_[i_ + 2:]).encode('latin-1'))
    return out
def pix(page, dpi=150):
    a = page.get_pixmap(dpi=dpi); return np.frombuffer(a.samples, np.uint8).reshape(a.h, a.w, a.n)[..., :3].astype(int)
ref = fitz.open(src_out)
for rnd in range(3):                                                           # 4) 逐段和原書比：疊回後反而比點陣圖更不像原書的（文字上方原本有半透明遮罩、淡化的卡圖）→ 不疊
    out = build(keep_rects); out = fitz.open('pdf', out.tobytes(garbage=4, deflate=True)); bad = 0
    for pi, (keep, drop) in keep_rects.items():
        if not keep: continue
        O, R, N = pix(src[pi]), pix(ref[pi]), pix(out[pi]); sc = 150 / 72 * out[pi].rect.width / src[pi].rect.width
        good = []
        for r in keep:
            y0, y1, x0, x1 = int(r.y0 * sc), int(r.y1 * sc) + 1, int(r.x0 * sc), int(r.x1 * sc) + 1
            e_new = np.abs(N[y0:y1, x0:x1] - O[y0:y1, x0:x1]).mean(); e_ras = np.abs(R[y0:y1, x0:x1] - O[y0:y1, x0:x1]).mean()
            if e_new > e_ras + 6: drop.append(r); bad += 1
            else: good.append(r)
        keep_rects[pi] = (good, drop)
    print('第 %d 輪：不像原書而改回點陣圖的 span %d 個' % (rnd + 1, bad))
    if not bad: break
total = sum(len(k) for k, _ in keep_rects.values())
for pi, (k, _) in keep_rects.items():
    if k: print('p%d 保留 %d 個 span' % (pi + 1, len(k)))
    if k and '--list' in sys.argv: print('   ', ' | '.join(TXT[id(r)].strip() for r in k))
out.save(dst, garbage=4, deflate=True)
keep_rects = {pi: k for pi, (k, _) in keep_rects.items()}
# ---- 驗證 ----
chk = fitz.open(dst); ref = fitz.open(src_out); worst_t = 0; leak = []
for pi in range(len(chk)):
    t = time.time(); a = chk[pi].get_pixmap(dpi=96); worst_t = max(worst_t, time.time() - t)
    b = ref[pi].get_pixmap(dpi=96)
    A = np.frombuffer(a.samples, np.uint8).reshape(a.h, a.w, a.n)[..., :3].astype(int)
    Bm = np.frombuffer(b.samples, np.uint8).reshape(b.h, b.w, b.n)[..., :3].astype(int)
    d = np.abs(A - Bm).max(axis=2) > 40
    sc = 96 / 72 * (chk[pi].rect.width / src[pi].rect.width)
    for r in keep_rects.get(pi, []):
        d[max(0, int(r.y0 * sc) - 3):int(r.y1 * sc) + 3, max(0, int(r.x0 * sc) - 3):int(r.x1 * sc) + 3] = False
    if d.sum() > 3: leak.append((pi + 1, int(d.sum())))
print('共保留', total, '| 每頁繪製最慢 %.2f 秒' % worst_t, '| 保留範圍外的差異:', leak or '無', '→', dst, '%.1f MB' % (os.path.getsize(dst) / 1e6))
