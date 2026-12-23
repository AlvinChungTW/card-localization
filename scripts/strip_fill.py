# -*- coding: utf-8 -*-
"""
strip_fill.py — 色條／標籤／標題列的去英文：**只補字母像素，保留底色的明暗、亮光、刷紋**。

為什麼要有：色條文字後面常有一塊反光或漸層（綠色標題列的白色反光、黃色名字列的亮帶、藍色色條的高光）。
舊做法「整個文字矩形逐列內插」會把這塊亮光抹平：看不出字，但和原卡不一樣；而且黑底標題列的兩端會帶進灰色。
（2026-12-16 Outer Rim 資料庫牌：46 張步驟卡標題反光全被抹平、14 張黑底標題列右端偏灰，v2 才修好。）

做法：
  1. 找字母（letter_mask）：每列和「同列附近最亮（深字）／最暗（亮字）」的底色比，差很多的就是字。
     - 字母帶：用「像真字母」的連通塊（夠高、不碰色條上下邊）決定上下範圍與左右範圍；
       連在一起的整個單字、和刷紋相連的 J／H、g／j 的下緣都要收進來（寬度上限放寬、高度上限 55）。
     - 字母帶內的小筆畫（i 的點、撇號、句點）一併納入；外擴 5px（亮字 9px，含光暈）。
  2. 補（fill_rows）：每列獨立做水平方向多尺度正規化內插（σ 3→140），所以上下的線條、亮帶不會混在一起；
     反光峰值整個藏在字下面時，左右內插看不到 → 用字母帶正上方／正下方的乾淨列學「左右內插漏掉的橫向起伏」補回去；
     再上下輕微平滑（避免逐列條紋），加上同列的細雜訊（避免一塊太平）。
  3. 第二輪：補完在字母帶內再找一次明顯的字塊（漏掉的字母），加進遮罩重補，最多 2 次。

用法（本機）：
    from strip_fill import strip_fill, letter_centre
    out, M, info = strip_fill(card_bgr, (x0, y0, x1, y1), polarity='dark')   # 深字淺底；亮字深底用 'light'
    cx, cy = letter_centre(orig_bgr, removed_bgr, (x0, y0, x1, y1))           # 排單行中文用：英文字母本身的中心
CLI：
    py strip_fill.py <in.png> <out.png> x0 y0 x1 y1 [dark|light] [thr]
    → out.png（補好的圖）＋ out_mask.png（紅色＝補的像素，檢查用）
"""
import sys
import numpy as np, cv2


def _gray(img, polarity):
    img = img.astype(np.float32)
    return img.min(2) if polarity == 'dark' else img.max(2)


def letter_mask(img, zone, polarity='dark', thr=28, win=45, hmax=55, wmax=260, grow=None):
    """回傳 (M, info)。M：整張圖大小的 bool 遮罩（只在 zone 內）。info：band（字母帶上下）、xr（左右）、n（字塊數）"""
    x0, y0, x1, y1 = zone
    g = _gray(img[y0:y1, x0:x1], polarity)
    k = np.ones((1, win), np.uint8)
    if polarity == 'dark':
        bg = cv2.dilate(g, k); d = (bg - g) > thr
    else:
        bg = cv2.erode(g, k); d = (g - bg) > thr
    d = d.astype(np.uint8)
    n, l, st, _ = cv2.connectedComponentsWithStats(d, 8)
    H, W = d.shape
    comps = [i for i in range(1, n)
             if st[i, 4] >= 6 and st[i, 3] <= hmax and st[i, 2] <= wmax
             and not (st[i, 3] <= 4 and st[i, 2] >= 40)]                       # 細長橫線（框線、分隔線）不算
    inner = [i for i in comps if st[i, 1] >= 3 and st[i, 1] + st[i, 3] <= H - 3 and st[i, 3] >= 6 and st[i, 4] >= 20]
    M = np.zeros(img.shape[:2], bool)
    if not inner:
        return M, dict(band=None, xr=None, n=0)
    hs = np.array([st[i, 3] for i in inner])
    hcut = max(6, 0.45 * np.percentile(hs, 90))                                 # 像真字母的高度（排除小雜點、刷紋碎片）
    core = [i for i in inner if st[i, 3] >= hcut]
    tops = np.array([st[i, 1] for i in core]); bots = np.array([st[i, 1] + st[i, 3] for i in core])
    band = (int(tops.min()) - 3, int(bots.max()) + 3)
    xs = [st[i, 0] for i in core] + [st[i, 0] + st[i, 2] for i in core]
    xr = (int(min(xs)) - 25, int(max(xs)) + 25)
    keep = np.zeros_like(d)
    for i in comps:
        cy = st[i, 1] + st[i, 3] / 2; cx = st[i, 0] + st[i, 2] / 2
        ov = max(0, min(band[1], st[i, 1] + st[i, 3]) - max(band[0], st[i, 1])) / max(1, st[i, 3])
        # 中心在字母帶內，且至少 70% 的高度在帶內：收得到 g／j 下緣、和刷紋相連的 J／H，不會收進色條上緣延伸下來的刷紋
        if band[0] <= cy <= band[1] and xr[0] <= cx <= xr[1] and ov >= 0.7:
            keep[l == i] = 1
    grow = grow or (5 if polarity == 'dark' else 9)
    ky = np.nonzero(keep.any(1))[0]
    band = (min(band[0], int(ky.min()) - 2), max(band[1], int(ky.max()) + 2))     # 含 g、j 的下緣（會超出字母帶）
    m = cv2.dilate(keep, np.ones((grow, grow), np.uint8)).astype(bool)
    lim = np.zeros_like(m)
    lim[max(0, band[0] - 3):min(H, band[1] + 4), max(0, xr[0]):min(W, xr[1])] = True
    M[y0:y1, x0:x1] = m & lim
    return M, dict(band=(band[0] + y0, band[1] + y0), xr=(xr[0] + x0, xr[1] + x0), n=len(core))


def _hinterp(img, M):
    """每列獨立、水平方向多尺度正規化內插（M 為要補的像素）"""
    W = (~M).astype(np.float32); out = img.copy(); have = ~M
    for s in (3, 8, 20, 50, 140):
        num = cv2.GaussianBlur(img * W[..., None], (0, 0), sigmaX=s, sigmaY=0.01)
        den = cv2.GaussianBlur(W, (0, 0), sigmaX=s, sigmaY=0.01)[..., None]
        est = num / np.maximum(den, 1e-6); ok = (den[..., 0] > 0.08) & ~have
        out[ok] = est[ok]; have |= ok
    return out


def _vcorrect(img, M, out, nref=10):
    """反光／亮帶的峰值整個藏在字下面時，左右內插看不到。用字母帶正上方、正下方的乾淨列學「左右內插漏掉的橫向起伏」，
    依列的位置內插後補回去。橫向均勻的線條（框線、深色線）在上下列的誤差≈0，不會被帶進來。"""
    H = M.shape[0]; R = np.nonzero(M.any(1))[0]
    if not len(R):
        return out
    r0, r1 = int(R.min()), int(R.max())
    U = M[r0:r1 + 1].any(0)
    # 參考列要和字母列「同一種底」：字母左右兩側乾淨處的顏色接近（差 < 12）。
    # 色條上下緣的深色帶、框線左右明暗不均，拿來學會把那些結構帶進字的位置（實測出現方塊）。
    side = ~U
    if side.sum() >= 10:
        ref_side = img[r0:r1 + 1][:, side].mean(0)
        def similar(q): return float(np.abs(img[q][side] - ref_side).mean()) < 12
    else:
        def similar(q): return False
    top = [q for q in range(r0 - 1, max(-1, r0 - 1 - nref), -1) if not M[q].any() and similar(q)]
    bot = [q for q in range(r1 + 1, min(H, r1 + 1 + nref)) if not M[q].any() and similar(q)]
    def err(rows):
        if not rows:
            return None
        blk = img[rows]; Mu = np.repeat(U[None, :], len(rows), 0)
        e = (blk - _hinterp(blk, Mu)).mean(0)
        return cv2.GaussianBlur(e[None], (0, 0), sigmaX=6, sigmaY=0.01)[0]      # 只要平緩的起伏
    Et, Eb = err(top), err(bot)
    if Et is None and Eb is None:
        return out
    Et = Eb if Et is None else Et; Eb = Et if Eb is None else Eb
    rows = img[r0:r1 + 1]; Mu = np.repeat(U[None, :], len(rows), 0)
    base = _hinterp(rows, Mu)                                   # 和上下列同樣的算法（整段 U 都當成要補）
    for i, r in enumerate(range(r0, r1 + 1)):
        if not M[r].any():
            continue
        t = (r - r0) / max(1, r1 - r0)
        F = base[i] + (1 - t) * Et + t * Eb
        # 同列字與字之間的乾淨像素：和 F 的差平滑後補上（讓估計貼合這一列的實際亮度）
        cl = (U & ~M[r]).astype(np.float32)
        if cl.sum() >= 5:
            res = (img[r] - F) * cl[:, None]
            num = cv2.GaussianBlur(res[None], (0, 0), sigmaX=12, sigmaY=0.01)[0]
            den = cv2.GaussianBlur(cl[None, :], (0, 0), sigmaX=12, sigmaY=0.01)[0][:, None]
            F = F + np.where(den > 0.05, num / np.maximum(den, 1e-6), 0) * np.clip(den * 4, 0, 1)
        out[r, M[r]] = F[M[r]]
    return out


def fill_rows(img, M, seed=5):
    """M 內的像素：每列水平多尺度內插 ＋ 上下乾淨列學到的橫向起伏 ＋ 上下輕微平滑 ＋ 同列細雜訊。回傳 float32。"""
    img = img.astype(np.float32)
    out = _hinterp(img, M)
    out = _vcorrect(img, M, out)
    sm = cv2.GaussianBlur(out, (0, 0), sigmaX=1.5, sigmaY=1.2); out[M] = sm[M]
    hp = img - cv2.GaussianBlur(img, (0, 0), sigmaX=2.5, sigmaY=0.01)
    rng = np.random.default_rng(seed)
    for r in np.nonzero(M.any(1))[0]:
        free = ~M[r]
        if free.sum() < 10:
            continue
        sd = np.median(np.abs(hp[r][free]), axis=0) * 1.48
        out[r, M[r]] += rng.normal(0, 1, (int(M[r].sum()), 1)) * sd
    return out


def strip_fill(img, zone, polarity='dark', thr=28, passes=2, **kw):
    """回傳 (out uint8, M 實際補的像素, info)。只改 zone 內的像素。"""
    x0, y0, x1, y1 = zone
    M, info = letter_mask(img, zone, polarity, thr=thr, **kw)
    out = img.copy()
    if not M.any():
        return out, M, info
    sub = (slice(y0, y1), slice(x0, x1))
    f = fill_rows(img[sub], M[sub])
    lim = np.zeros(img.shape[:2], bool)
    by0, by1 = info['band']; bx0, bx1 = info['xr']
    lim[max(y0, by0 - 3):min(y1, by1 + 4), max(x0, bx0):min(x1, bx1)] = True
    for it in range(passes):                                                    # 第二輪：補完還找得到的字塊
        g2 = _gray(np.clip(f, 0, 255), polarity)
        k = np.ones((1, 61), np.uint8)
        d2 = ((cv2.dilate(g2, k) - g2) if polarity == 'dark' else (g2 - cv2.erode(g2, k))) > thr + 12
        d2 = (d2 & lim[sub]).astype(np.uint8)
        n2, l2, st2, _ = cv2.connectedComponentsWithStats(d2, 8); add = np.zeros_like(d2)
        for i in range(1, n2):
            if st2[i, 3] >= 8 and st2[i, 4] >= 20 and not (st2[i, 3] <= 4 and st2[i, 2] >= 40):
                add[l2 == i] = 1
        if not add.any():
            break
        M[sub] |= cv2.dilate(add, np.ones((7, 7), np.uint8)).astype(bool) & lim[sub]
        f = fill_rows(img[sub], M[sub], seed=6 + it)
    out[sub] = np.clip(np.round(f), 0, 255).astype(np.uint8)
    keepM = M[sub]; o = out[sub]; o[~keepM] = img[sub][~keepM]                  # 遮罩外逐像素保持原樣
    return out, M, info


def letter_centre(orig, removed, zone, thr=60):
    """單行文字（標題、名稱、標籤、膠囊）排中文用：英文字母本身的中心（原圖與去英文圖差 > thr 的像素）。
    不要用一般門檻（>25）的差異：清除範圍邊緣、色條兩端的小改動會把範圍拉寬，置中就跑掉（曾偏 99px）。"""
    x0, y0, x1, y1 = zone
    D = (np.abs(orig[y0:y1, x0:x1].astype(int) - removed[y0:y1, x0:x1].astype(int)).max(2) > thr).astype(np.uint8)
    D = cv2.morphologyEx(D, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)); ys, xs = np.nonzero(D)
    if len(xs) < 40:
        return (x0 + x1) / 2, (y0 + y1) / 2
    return x0 + (np.percentile(xs, 1) + np.percentile(xs, 99)) / 2, y0 + (np.percentile(ys, 3) + np.percentile(ys, 97)) / 2


if __name__ == '__main__':
    sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
    from imgio import imread, imwrite
    a = sys.argv[1:]
    im = imread(a[0])[:, :, :3]
    zone = tuple(int(v) for v in a[2:6]); pol = a[6] if len(a) > 6 else 'dark'; thr = int(a[7]) if len(a) > 7 else 28
    out, M, info = strip_fill(im, zone, pol, thr=thr)
    imwrite(a[1], out)
    vis = im.copy(); vis[M] = (0, 0, 255); imwrite(a[1].rsplit('.', 1)[0] + '_mask.png', vis)
    print(dict(px=int(M.sum()), **{k: v for k, v in info.items()}))
