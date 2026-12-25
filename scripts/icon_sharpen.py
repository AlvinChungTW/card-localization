# -*- coding: utf-8 -*-
"""
icon_sharpen.py — 句中圖示放大後銳化，並校正不透明度，讓 GIMP 裡的圖示和原卡一樣黑、一樣清楚

用法：py icon_sharpen.py <plan.json> <圖示資料夾> <輸出 plan.json> [icons.json]
  依 plan 裡每個圖示的 w×h，先在本機放大好、存進 <圖示資料夾>/sized/，輸出的 plan 改指向這些檔案；
  render_plan 用輸出的 plan（GIMP 不再縮放）。原圖示檔和原 plan 不變，可重複執行。

處理兩件事：
  1. 放大（Lanczos）後銳化亮度；結果限制在鄰近像素原有的明暗範圍內，不會出現白邊、黑邊。
  2. 剪下的圖示，內部不透明度常只有 90～95%。GIMP 3 在線性色彩空間混合，5% 的紙色就會讓黑色明顯變灰，
     中間調也會變淺。所以把接近不透明的補滿，
     其餘的顏色和不透明度重算成「線性混合後和原卡同色」（逐色版計算，彩色、深底淺色都適用）。
  換算需要圖示後面的底色：icons.json 的 bg（BGR）；沒有就依圖示深淺假設（深色圖示＝淺紙、淺色圖示＝深底）。
字型渲染的圖示（fixed）本來就清楚，不處理。
"""
import sys, os, json
import cv2, numpy as np

AMOUNT, SIGMA = 1.3, 1.5              # 銳化強度、半徑（px，放大後）
SOLID = (0.75, 0.90)                  # 不透明度從這裡開始補、到這裡補滿（只補不透明度，看起來的顏色不變）
unlin = lambda v: np.where(v <= 0.0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - 0.055)
lin = lambda v: np.where(v <= 0.04045, v / 12.92, ((np.maximum(v, 0) + 0.055) / 1.055) ** 2.4)


def _limit(sharp, plain):
    k = np.ones((3, 3), np.uint8)
    return np.clip(sharp, cv2.erode(plain, k), cv2.dilate(plain, k))


def sharpen(rgba, w, h, bg=None):
    """BGRA uint8 → 放大到 w×h、銳化、校正不透明度的 BGRA uint8"""
    a = rgba.astype(np.float32) / 255
    al = a[:, :, 3]
    if bg is None:
        dark = a[:, :, :3][al > 0.5].mean() < 0.5 if (al > 0.5).any() else True
        bg = (225, 225, 225) if dark else (35, 35, 35)
    P = np.array(bg, np.float32) / 255
    look = a[:, :, :3] * al[..., None] + P * (1 - al[..., None])         # 原卡看到的樣子
    # 縮小用 AREA；四周補底色，邊緣才不會放大出殘影
    q = 3; m = cv2.INTER_LANCZOS4 if w * h >= al.size else cv2.INTER_AREA
    T = np.clip(cv2.resize(look, (w, h), interpolation=m), 0, 1)
    A = np.clip(cv2.resize(al, (w, h), interpolation=m), 0, 1)
    pad = lambda v, c: cv2.copyMakeBorder(v, q, q, q, q, cv2.BORDER_CONSTANT, value=c)
    T, A = pad(T, [float(v) for v in P]), pad(A, 0)
    s = AMOUNT if w * h > 1.1 * al.size else AMOUNT * 0.4                # 沒放大的只輕微銳化
    usm = lambda v: _limit(v + s * (v - cv2.GaussianBlur(v, (0, 0), SIGMA)), v)
    Y = T.mean(axis=2); T = np.clip(T + (usm(Y) - Y)[..., None], 0, 1)   # 只動亮度，不產生雜色
    A = usm(A)
    lp, lt = lin(P), lin(T)                                              # 要的結果：lt = A·lin(C) + (1−A)·lp，C 必須在 0～1
    need = np.where(lt < lp, (lp - lt) / np.maximum(lp, 1e-4), (lt - lp) / np.maximum(1 - lp, 1e-4)).max(axis=2)
    t = np.clip((A - SOLID[0]) / (SOLID[1] - SOLID[0]), 0, 1); fill = t * t * (3 - 2 * t)      # 補滿不透明度；顏色下一行重解，外觀不變
    A2 = np.where(A < 0.02, 0, np.clip(np.maximum(need, fill), 1 / 255, 1))
    C = np.clip(unlin((lt - (1 - A2[..., None]) * lp) / np.maximum(A2[..., None], 1 / 255)), 0, 1)
    C = np.where(A2[..., None] > 0, C, 0)
    return (np.dstack([C, A2])[q:-q, q:-q] * 255).round().astype(np.uint8)


def run(plan, icon_dir, icons=None):
    """回傳處理的圖示檔數；plan 內的圖示段落改指向 sized/ 的檔案"""
    icons = icons or {}; done = {}
    os.makedirs(os.path.join(icon_dir, 'sized'), exist_ok=True)
    for pc in plan.values():
        for it in pc['items']:
            for s in it['segs']:
                if s['type'] != 'icon' or not (s.get('w') and s.get('h')): continue
                src = s.get('file') or (s.get('name', s.get('id')) + '.png')
                info = icons.get(s.get('id')) or {}
                if info.get('fixed') or src.replace('\\', '/').startswith('sized/'): continue
                w, h = int(s['w']), int(s['h'])
                out = 'sized/%s_%dx%d.png' % (os.path.splitext(src)[0].replace('/', '_').replace('\\', '_'), w, h)
                if out not in done:
                    im = cv2.imdecode(np.fromfile(os.path.join(icon_dir, src), np.uint8), cv2.IMREAD_UNCHANGED)
                    if im is None: raise RuntimeError('讀不到圖示：' + src)
                    if im.ndim != 3 or im.shape[2] != 4: continue       # 沒有透明背景的不處理
                    cv2.imencode('.png', sharpen(im, w, h, info.get('bg')))[1].tofile(os.path.join(icon_dir, out)); done[out] = 1
                s['file'] = out
    return len(done)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 4: sys.exit(__doc__)
    plan = json.load(open(sys.argv[1], encoding='utf-8'))
    icons = json.load(open(sys.argv[4], encoding='utf-8')) if len(sys.argv) > 4 else None
    n = run(plan, sys.argv[2], icons)
    json.dump(plan, open(sys.argv[3], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('銳化並校正 %d 個圖示檔 → %s' % (n, sys.argv[3]))
