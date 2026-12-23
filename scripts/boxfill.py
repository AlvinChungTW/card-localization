import numpy as np, cv2

def boxfill(img, M, x0, y0, x1, y1, inset=4, sig=(14, 28, 56)):
    """（v2：修正整列遮罩時抄到字影的問題）文字框重建：低頻明暗（排除文字的正規化模糊，多尺度補大洞）＋每列殘差紋路（同列沒有字的地方複製）。
    M：要重建的像素（已膨脹的文字遮罩）。只改 M 內、且在 (x0..x1, y0..y1) 內的像素。"""
    out = img.astype(np.float32).copy()
    X0, Y0, X1, Y1 = x0 + inset, y0 + inset, x1 - inset, y1 - inset
    sub = out[Y0:Y1, X0:X1]; m = M[Y0:Y1, X0:X1].astype(bool)
    # v2 修正：區域內的框線、色條（和主要底色差很多的像素）不當背景，否則框下方估計偏暗 → 字形淡影
    gy = sub.mean(axis=2); med = np.median(gy[~m]) if (~m).any() else 0
    outl = np.abs(gy - med) > 45
    if (~m & ~outl).sum() < 0.3 * (~m).sum(): outl[:] = False          # 底色本身很雜（插圖上）：不排除
    W = (~m & ~outl).astype(np.float32)
    LF = np.zeros_like(sub); have = np.zeros(m.shape, bool)
    for s in sig:
        num = cv2.GaussianBlur(sub * W[..., None], (0, 0), s); den = cv2.GaussianBlur(W, (0, 0), s)[..., None]
        est = num / np.maximum(den, 1e-6); ok = (den[..., 0] > 0.02) & ~have
        LF[ok] = est[ok]; have |= ok
    R = sub - LF
    s = np.median(np.abs(R[~m & ~outl]), axis=0) * 1.4826 + 1e-3
    R = np.clip(R, -2.5 * s, 2.5 * s)
    H, Wd = m.shape
    fill = LF.copy()
    mf = m | outl                                                        # 殘差來源也排除框線
    okrows = np.nonzero((~mf).sum(axis=1) >= 8)[0]
    for r in range(H):
        free = np.nonzero(~mf[r])[0]
        if len(free) < 8:
            # v2 修正：整列幾乎都要補時，改用「最近一列有足夠乾淨像素」的殘差，且只取那一列的乾淨像素
            # （舊版取上方第 3 列、卻沒檢查那列是否也是字 → 抄到字的筆畫，形成淡淡的字影）
            if not len(okrows): continue
            rs = okrows[np.argmin(np.abs(okrows - r))]; src = np.nonzero(~mf[rs])[0]; rr = R[rs]; mrow = mf[rs]
        else: src = free; rr = R[r]; mrow = mf[r]
        hole = np.nonzero(m[r])[0]
        if not len(hole) or rr is None or not len(src): continue
        # 每個洞像素取同列最近的未遮罩像素殘差（左右鏡像拼接，避免整段重複同一點）
        idx = np.searchsorted(src, hole).clip(1, len(src) - 1)
        left = src[idx - 1]; right = src[idx]
        dl = hole - left; dr = right - hole
        pick = np.where(dl <= dr, left - dl, right + dr)
        pick = np.clip(pick, src.min(), src.max())
        ok2 = ~mrow[pick]
        val = np.where(ok2[:, None], rr[pick], 0)
        fill[r, hole] = LF[r, hole] + val
    sub[m] = fill[m]
    out[Y0:Y1, X0:X1] = sub
    return np.clip(out, 0, 255).round().astype(np.uint8)


def spots(img, M, x0, y0, x1, y1, thr=16):
    """重建後殘留的小斑點（句點、字邊）：和 7x7 中值差很多的小塊，限定在原遮罩附近。"""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.int16)
    med = cv2.medianBlur(g.astype(np.uint8), 9).astype(np.int16)
    d = (np.abs(g - med) > thr)
    near = cv2.dilate(M.astype(np.uint8), np.ones((25, 25), np.uint8)) > 0
    Z = np.zeros_like(d); Z[y0 + 4:y1 - 4, x0 + 4:x1 - 4] = True
    d &= near & Z
    n, lab, st, _ = cv2.connectedComponentsWithStats(d.astype(np.uint8))
    keep = np.zeros(n, bool)
    for i in range(1, n): keep[i] = st[i][2] <= 14 and st[i][3] <= 14
    sp = keep[lab]
    return cv2.dilate(sp.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
