# -*- coding: utf-8 -*-
# 符號字型（book.json 的 glyph_icons：頁碼方框、彩色圓圈編號、勾號）→ 圖片圖示（2026-12-24 EUPoP 規則書）
# 02 已把這些字型的片段換成代號 {前綴字級_字元}（例：{bp10_22}＝灰底白字的頁碼方框 22、{kz12_28}＝紅色圓圈 8）。
# 這支程式：
#   1) 從原圖（pages_orig）剪下每個代號第一次出現的圖形：背景差異當 alpha、補滿圖形內的洞（方框、圓圈裡的白字維持原色）
#      → <工作資料夾>/icons2/<代號>.png，縮放 GLYPH_SCALE 倍（中文放大後，圖示跟著大一點）
#   2) 每個出現位置屬於哪個段落（落在段落的行矩形內）→ extra_clear（04 整塊清除）
#   3) 寫回 book.json：image_icons（代號 → 檔案、寬高）、extra_clear
# 只在插圖上、不屬於任何段落的（插圖上的編號標記）不處理：02 已把只有代號的段落保留原圖。
# 譯文照英文直接寫代號（{bp10_22}），10 排字時放回圖片。
import json, os, re
import numpy as np, cv2
import pymupdf as fitz
from book import W, S, PDF, MIN_PT, CFG, CFG_PATH, glyph_prefix, glyph_token

GLYPH_SCALE = CFG.get('glyph_scale', 1.15)
B = json.load(open(W('blocks_v2.json'), encoding='utf-8'))
doc = fitz.open(PDF); os.makedirs(W('icons2'), exist_ok=True)
def imread(p): return cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
def imwrite(p, im): cv2.imencode('.png', im)[1].tofile(p)

def cut(img, box):
    x0, y0, x1, y1 = box
    c = img[y0:y1, x0:x1].astype(np.int16)
    edge = np.concatenate([c[0], c[-1], c[:, 0], c[:, -1]])
    bg = np.median(edge, axis=0)
    d = np.abs(c - bg).max(axis=2)
    m = (d > 30).astype(np.uint8)
    if m.sum() == 0: return None
    ff = m.copy(); h, w = m.shape; mask = np.zeros((h + 2, w + 2), np.uint8)
    for (sx, sy) in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        if ff[sy, sx] == 0: cv2.floodFill(ff, mask, (sx, sy), 2)
    solid = (ff != 2).astype(np.uint8)                                  # 外面以外的都算圖形（補滿洞）
    n, lab, st, _ = cv2.connectedComponentsWithStats(solid, connectivity=8)
    if n > 2:                                                           # 只留最大的圖形（剪框常帶到相鄰的句點、括號、上一行的字尾）
        solid = (lab == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    solid = solid.astype(np.float32)
    soft = np.clip(d / 60.0, 0, 1).astype(np.float32)
    alpha = np.where(solid > 0, np.maximum(soft, cv2.erode(solid, np.ones((3, 3), np.uint8))), 0)
    ys, xs = np.where(alpha > 0.05)
    if len(xs) == 0: return None
    a0, a1, b0, b1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    rgba = np.dstack([img[y0:y1, x0:x1], (alpha * 255).astype(np.uint8)])[b0:b1, a0:a1]
    if GLYPH_SCALE != 1:
        rgba = cv2.resize(rgba, (max(1, round(rgba.shape[1] * GLYPH_SCALE)), max(1, round(rgba.shape[0] * GLYPH_SCALE))), interpolation=cv2.INTER_CUBIC)
    return rgba

from book import GLYPH_ICONS
GPAT = re.compile(r'(?:%s)\d+_' % '|'.join(re.escape(v) for v in GLYPH_ICONS.values()))   # 只有 glyph_icons 前綴的代號是 07b 做的（其他圖片圖示不動）
icons = {k: v for k, v in CFG.get('image_icons', {}).items() if not GPAT.match(k)}   # 符號代號每次重做
old_g = CFG.get('_glyph_clear', {})                                     # 上次 07b 加的清除範圍：先扣掉（手動加的 extra_clear 不動）
extra = {}
for k, v in CFG.get('extra_clear', {}).items():
    keep = [r for r in v if r not in old_g.get(k, [])]
    if keep: extra[k] = keep
gl = {}
made = 0; occ = 0; orphan = 0
for pi, pg in enumerate(doc):
    p = str(pi + 1)
    if p not in B: continue
    img = None
    for blk in pg.get_text('rawdict')['blocks']:
        for l in blk.get('lines', []):
            for sp in l['spans']:
                if sp['size'] < MIN_PT or not glyph_prefix(sp['font']): continue
                # 片段內以空白分成「字」，每個字一個代號（和 02 一致）
                words, cur = [], []
                for ch in sp['chars']:
                    if ch['c'].isspace():
                        if cur: words.append(cur); cur = []
                    else: cur.append(ch)
                if cur: words.append(cur)
                toks = glyph_token(sp['font'], sp['size'], ' '.join(''.join(c['c'] for c in w) for w in words))
                for tok, w in zip(toks, words):
                    x0 = min(c['bbox'][0] for c in w); y0 = min(c['bbox'][1] for c in w)
                    x1 = max(c['bbox'][2] for c in w); y1 = max(c['bbox'][3] for c in w)
                    box = [int(x0 * S) - 3, int(y0 * S) - 3, int(np.ceil(x1 * S)) + 3, int(np.ceil(y1 * S)) + 3]
                    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                    owner = None
                    for b in B[p]:
                        for ln in b['lines']:
                            if ln[0] - 30 <= cx <= ln[2] + 30 and ln[1] - 8 <= cy <= ln[3] + 8: owner = b['id']; break
                        if owner: break
                    if owner is None: orphan += 1; continue
                    occ += 1
                    extra.setdefault(owner, []); gl.setdefault(owner, [])
                    if box not in extra[owner]: extra[owner].append(box); gl[owner].append(box)
                    name = tok.strip('{}')
                    if name not in icons:
                        if img is None: img = imread(W('pages_orig', f'page_{p}.png'))
                        rgba = cut(img, box)
                        if rgba is None: continue
                        fn = name + '.png'; imwrite(W('icons2', fn), rgba)
                        icons[name] = dict(file=fn, w=int(rgba.shape[1]), h=int(rgba.shape[0]))
                        ob = next(b for b in B[p] if b['id'] == owner)          # cap＝這段英文的大寫字高（字級 × 0.7，同樣乘 GLYPH_SCALE）→ 排字時依原書比例跟著字級放大
                        icons[name]['cap'] = round(0.7 * ob['size'] * S * GLYPH_SCALE, 1); made += 1
cfg = json.load(open(CFG_PATH, encoding='utf-8'))
cfg['image_icons'] = icons; cfg['extra_clear'] = extra
cfg['_glyph_clear'] = gl
json.dump(cfg, open(CFG_PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'圖示 {made} 個新做（共 {len(icons)}）、段落內出現 {occ} 處、插圖上（保留原圖）{orphan} 處 → icons2/、book.json')
# 總表：目視檢查剪得對不對
names = sorted(n for n in icons if os.path.exists(W('icons2', icons[n]['file'])) and GPAT.match(n))
if names:
    cell = 90; cols = 10; sheet = np.full((cell * ((len(names) + cols - 1) // cols), cell * cols, 3), 255, np.uint8)
    for i, n in enumerate(names):
        im = cv2.imdecode(np.fromfile(W('icons2', icons[n]['file']), np.uint8), cv2.IMREAD_UNCHANGED)
        h, w = im.shape[:2]; r = min(1.0, 60 / max(h, w)); im = cv2.resize(im, (max(1, int(w * r)), max(1, int(h * r))))
        a = im[:, :, 3:4] / 255.0; y, x = (i // cols) * cell + 5, (i % cols) * cell + 5
        reg = sheet[y:y + im.shape[0], x:x + im.shape[1]]; reg[:] = (im[:, :, :3] * a + reg * (1 - a)).astype(np.uint8)
        cv2.putText(sheet, n[:12], ((i % cols) * cell + 2, (i // cols) * cell + 82), cv2.FONT_HERSHEY_SIMPLEX, 0.33, (0, 0, 200), 1)
    imwrite(W('icons2', '_glyph_sheet.png'), sheet)
