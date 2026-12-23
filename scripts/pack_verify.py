"""
pack_verify.py — 逐像素驗證緊密排列的結果：每張卡在新頁面上的格子，必須和原成品該卡的裁切範圍完全相同。

用法：py pack_verify.py <pack_layout.json> <原成品各頁合成 PNG 樣式，含 {p}> <緊密排列各頁合成 PNG 樣式，含 {p}>
例：  py pack_verify.py pack.json "src_p{p}.png" "pack_p{p}.png"
原成品各頁用 export_page_composite(src, p, ...) 匯出；緊密排列各頁用 export_page_composite(dst, p, ...)。
另外檢查：卡片格子之間沒有空白（相鄰格子緊貼），裁切線只畫在格子外。
"""
import sys, json
import numpy as np
from PIL import Image
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

L = json.load(open(sys.argv[1], encoding='utf-8'))
src_pat, dst_pat = sys.argv[2], sys.argv[3]
CW, CH = L['cell']
cache = {}


def img(pat, p):
    k = (pat, p)
    if k not in cache:
        cache[k] = np.asarray(Image.open(pat.format(p=p)).convert('RGB')).astype(np.int16)
    return cache[k]


bad = 0
cells = {}
for c in L['cards']:
    a = img(src_pat, c['src_page'])[c['sy']:c['sy'] + CH, c['sx']:c['sx'] + CW]
    b = img(dst_pat, c['dst_page'])[c['ty']:c['ty'] + CH, c['tx']:c['tx'] + CW]
    d = int((np.abs(a - b).max(axis=2) > 0).sum())
    if d: bad += 1; print('DIFF', c['key'], d, 'px')
    cells.setdefault(c['dst_page'], []).append((c['tx'], c['ty']))
# 緊貼：同一排相鄰格子的 x 差剛好 CW，同一欄相鄰格子的 y 差剛好 CH
gaps = 0
for p, cs in cells.items():
    xs = sorted({x for x, _ in cs}); ys = sorted({y for _, y in cs})
    gaps += sum(1 for i in range(1, len(xs)) if xs[i] - xs[i - 1] != CW)
    gaps += sum(1 for i in range(1, len(ys)) if ys[i] - ys[i - 1] != CH)
print(f'{len(L["cards"])} cards, cell {CW}x{CH}, {L["cols"]}x{L["rows"]} per page, {L["pages"]} page(s)')
print(f'cards with pixel differences: {bad}; gaps between cells: {gaps}')
sys.exit(1 if bad or gaps else 0)
