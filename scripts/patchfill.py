# -*- coding: utf-8 -*-
"""
patchfill.py — 有紋理的背景（星空、雜訊紙、霧面色塊）去英文：低頻明暗＋「隨機小塊」紋理拼貼

為什麼：boxfill 的紋路是「同列最近的乾淨像素」鏡像複製 →
  ① 字很多、整列都是字時會出現一條條橫紋；
  ② 同列有句中圖示、框線時，會把圖示外框抄到旁邊（2026-12-23 星河交匯小型擴充卡牌：B／C 六角圖示右邊出現淡淡的外框）。
patchfill 的紋路改成從「整塊都乾淨」的隨機小塊取（漢寧窗重疊混合），不會有方向性條紋，也不會抄到圖示。

兩個函式（輸入 BGR uint8，回傳新圖；只改 F 為 True 的像素）：
1) patchfill(img, F, zone, avoid, …)
   - 低頻：zone 內排除 avoid 的多尺度正規化模糊（σ 10/20/40）。
   - 紋路：zone 內殘差（原圖−低頻），取「整塊不碰 avoid」的 P×P 小塊，優先取高度相近（±30px）的。
   - avoid：不能當來源的像素（所有字、句中圖示、框線、彩色裝飾…）。F 也要包含在 avoid 裡。
2) band_fill(img, F, band, avoid, src_img=None, src_zone=None, src_avoid=None, …)
   - 給「很窄、字幾乎占滿」的標題列（框內沒有乾淨紋理可借）：
     低頻＝每列水平方向的正規化內插（σx 大、σy 小，保留上方框線往下的光暈漸層、左右明暗）；同列都沒有乾淨像素時，
     依可信度平滑放寬上下範圍（不跳接，避免直線接縫）；整條都是字時，用框兩端外側每列的中位數左右內插。
   - 紋路：從 src_img 的 src_zone（例：同卡或別張卡的空白內文區）取殘差小塊；負的殘差最多壓暗低頻的 40%（暗底不會出現純黑）。
   - 字距大的標題，字與字之間的縫留著原本的光暈 → F 先做水平閉運算把整段字連成一塊（呼叫端處理，見 removal-methods.md）。

驗收照常：removal_check（範圍外改動 0）、ghost_scan、放大＋提高亮度看接縫。
"""
import numpy as np, cv2


def _lowfreq(sub, ok, sig=(10, 20, 40), min_den=0.05):
    Wt = ok.astype(np.float32); LF = np.zeros_like(sub); have = np.zeros(ok.shape, bool)
    for s_ in sig:
        num = cv2.GaussianBlur(sub * Wt[..., None], (0, 0), s_); den = cv2.GaussianBlur(Wt, (0, 0), s_)[..., None]
        est = num / np.maximum(den, 1e-6); m = (den[..., 0] > min_den) & ~have; LF[m] = est[m]; have |= m
    if not have.all():                                       # 仍有空洞：用整區乾淨像素的中位色
        LF[~have] = np.median(sub[ok], axis=0) if ok.any() else sub.reshape(-1, 3).mean(0)
    return LF


def _clean_spots(bad, P, extra=None):
    """整塊 P×P 都沒有 bad 的左上角座標"""
    ii = cv2.integral(bad.astype(np.uint8)); h, w = bad.shape
    if h <= P or w <= P: return np.zeros((0, 2), int)
    Y, X = np.arange(0, h - P, 3), np.arange(0, w - P, 3)       # 向量運算：整頁大小的區域也只要幾十毫秒
    s = ii[np.ix_(Y + P, X + P)] - ii[np.ix_(Y, X + P)] - ii[np.ix_(Y + P, X)] + ii[np.ix_(Y, X)]
    a, b = np.nonzero(s == 0); pts = np.stack([Y[a], X[b]], 1)
    if extra is not None: pts = np.array([q for q in pts if extra(q[0], q[1])], int)
    return pts.reshape(-1, 2)


def _tile(shape, F, R, clean, P, step, rng, near_rows=None):
    h, w = shape; acc = np.zeros((h, w, 3), np.float32); wsum = np.zeros((h, w), np.float32)
    win = np.outer(np.hanning(P + 2)[1:-1], np.hanning(P + 2)[1:-1]).astype(np.float32)
    for yy in range(-P // 2, h, step):
        for xx in range(-P // 2, w, step):
            ya, xa = max(0, yy), max(0, xx); yb, xb = min(h, yy + P), min(w, xx + P)
            if yb <= ya or xb <= xa or not F[ya:yb, xa:xb].any(): continue
            cand = clean
            if near_rows is not None:
                c2 = clean[np.abs(clean[:, 0] - yy) < near_rows]
                if len(c2): cand = c2
            cy, cx = cand[rng.integers(len(cand))]
            acc[ya:yb, xa:xb] += R[cy + ya - yy:cy + yb - yy, cx + xa - xx:cx + xb - xx] * win[ya - yy:yb - yy, xa - xx:xb - xx, None]
            wsum[ya:yb, xa:xb] += win[ya - yy:yb - yy, xa - xx:xb - xx]
    return np.where(wsum[..., None] > 1e-3, acc / np.maximum(wsum, 1e-3)[..., None], 0)


def patchfill(img, F, zone, avoid, seed=0, P=18, step=10, sig=(10, 20, 40)):
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = zone; sub = img[y0:y1, x0:x1].astype(np.float32); f = F[y0:y1, x0:x1].astype(bool)
    if not f.any(): return img.copy()
    bad = cv2.dilate((avoid[y0:y1, x0:x1] | F[y0:y1, x0:x1]).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    LF = _lowfreq(sub, ~bad, sig); R = sub - LF
    clean = np.zeros((0, 2), int)
    for p_ in (P, P * 2 // 3, P // 2):                       # 乾淨空間不夠大時縮小塊
        clean = _clean_spots(bad, p_)
        if len(clean): P = p_; break
    res = _tile(f.shape, f, R, clean, P, max(3, min(step, P // 2 + 1)), rng, near_rows=30) if len(clean) else np.zeros_like(sub)
    res = np.maximum(res, -0.4 * LF)                         # 暗底不會被負的紋路壓成純黑
    out = img.copy(); fill = np.clip(LF + res, 0, 255).astype(np.uint8)
    o = out[y0:y1, x0:x1]; o[f] = fill[f]
    return out


def band_fill(img, F, band, avoid, src_img=None, src_zone=None, src_avoid=None, seed=0, P=16, step=8, max_src_mean=None):
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = band; sub = img[y0:y1, x0:x1].astype(np.float32); f = F[y0:y1, x0:x1].astype(bool)
    if not f.any(): return img.copy()
    g = sub.max(2)
    ok = ~cv2.dilate((avoid[y0:y1, x0:x1] | f).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    ok &= (g - cv2.medianBlur(g.astype(np.uint8), 9).astype(np.float32)) < 20          # 亮點（星點、雜訊）不算低頻
    Wt = ok.astype(np.float32); acc = np.zeros_like(sub); wsum = np.zeros(f.shape + (1,), np.float32); rem = np.ones(f.shape + (1,), np.float32)
    for sx, sy in ((25, 1.5), (50, 1.5), (100, 1.5), (200, 1.5), (200, 5), (300, 15), (400, 40)):
        num = cv2.GaussianBlur(sub * Wt[..., None], (0, 0), sigmaX=sx, sigmaY=sy); den = cv2.GaussianBlur(Wt, (0, 0), sigmaX=sx, sigmaY=sy)[..., None]
        c = np.clip(den / 0.08, 0, 1) * rem
        acc += num / np.maximum(den, 1e-6) * c; wsum += c; rem = rem - c
    full = img.astype(np.float32); ww = f.shape[1]                                     # 整條都是字：框兩端外側每列中位數左右內插
    Lc = np.median(full[y0:y1, max(0, x0 - 14):x0 + 2], axis=1); Rc = np.median(full[y0:y1, x1 - 2:min(img.shape[1], x1 + 12)], axis=1)
    t = np.linspace(0, 1, ww)[None, :, None]
    LF0 = cv2.GaussianBlur((Lc[:, None, :] * (1 - t) + Rc[:, None, :] * t).astype(np.float32), (0, 0), sigmaX=1, sigmaY=2)
    LF = (acc + LF0 * rem) / np.maximum(wsum + rem, 1e-6)
    if src_img is None: src_img, src_avoid = img, avoid
    if src_zone is None: src_zone = band
    sx0, sy0, sx1, sy1 = src_zone; S = src_img[sy0:sy1, sx0:sx1].astype(np.float32)
    bad = cv2.dilate(src_avoid[sy0:sy1, sx0:sx1].astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
    Ws = (~bad).astype(np.float32)
    num = cv2.GaussianBlur(S * Ws[..., None], (0, 0), 12); den = cv2.GaussianBlur(Ws, (0, 0), 12)[..., None]
    RS = S - num / np.maximum(den, 1e-6); Sg = S.max(2)
    extra = (lambda yy, xx: Sg[yy:yy + P, xx:xx + P].mean() < max_src_mean) if max_src_mean else None
    clean = _clean_spots(bad, P, extra)
    res = _tile(f.shape, f, RS, clean, P, step, rng) if len(clean) else np.zeros_like(sub)
    res = np.maximum(res, -0.4 * LF)
    out = img.copy(); fill = np.clip(LF + res, 0, 255).astype(np.uint8)
    o = out[y0:y1, x0:x1]; o[f] = fill[f]
    return out
