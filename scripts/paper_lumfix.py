# -*- coding: utf-8 -*-
"""
paper_lumfix.py — 紙面淡斑修正：去英文改過的紙面像素，局部平均亮度拉回「沒改過的紙面」的底色。

為什麼要有：boxfill（或其他補法）在「整列都是字」的地方抄不到紙紋，會留下平而偏亮／偏暗的小方塊。
縮圖看不出來，放大或印出來看得到（2026-12-16 Outer Rim 資料庫牌的情報卡文字框）。

做法：
  - 底色：只用原卡就有、沒被改過、亮度接近紙色（和紙面中位數差 <35）的像素，做 σ=14 正規化模糊。
    深色插圖、框線（改後圖的梯度 >35，外擴 5px）不算進底色，否則插圖旁的紙會被拉暗。
  - 改過像素的局部平均（σ=3，只用改過的像素）和底色比，差 >1.5 才修正；
    限制：邊緣銳利的平塊只會變淡、不會完全消失（只調低頻）。修正量羽化 1.2px、上限 ±20，
    **只在紙面範圍內**（羽化不可跨出範圍，否則會動到範圍外的像素）。
  - 只調亮度（低頻），紙紋（高頻）保留。

另有 revert_nontext()：原卡附近沒有字、卻被改過的紙面像素（和大面積框線）還原成原卡。先跑它，再跑 lumfix。

用法：
    from paper_lumfix import revert_nontext, lumfix
    fixed, n = revert_nontext(orig_bgr, removed_bgr, paper_mask)
    fixed, corr = lumfix(orig_bgr, removed_bgr, paper_mask)      # paper_mask：bool，紙面文字框範圍（例如 zones 的 ink／paper 區）
CLI：
    py paper_lumfix.py <orig.png> <removed.png> <zones.json> <out.png>
    zones.json：gen_mask 格式的清單，只取 kind 為 ink／paper／box 的區域。
"""
import sys, json
import numpy as np, cv2


def _bg(g, ref, sx, sy):
    num = cv2.GaussianBlur(g * ref, (0, 0), sigmaX=sx, sigmaY=sy); den = cv2.GaussianBlur(ref, (0, 0), sigmaX=sx, sigmaY=sy)
    return num / np.maximum(den, 1e-3), den


def paper_dev(orig, removed, paper_mask, sx=40, sy=3):
    """回傳 (dev, C, Z)：改過的紙面像素，局部平均亮度 − 同列附近沒改過的紙色。removal_check 也用這個。"""
    O = orig.astype(np.float32); R = removed.astype(np.float32); Z = paper_mask.astype(bool)
    g = R.mean(2)
    ch = (np.abs(R - O).max(2) > 3) & Z
    lines = cv2.dilate((cv2.morphologyEx(np.clip(g, 0, 255).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 35).astype(np.uint8),
                       np.ones((5, 5), np.uint8)).astype(bool)
    base = Z & ~ch & ~lines
    if base.sum() < 300:
        return np.zeros(g.shape, np.float32), np.zeros(g.shape, np.float32), Z
    loc, _ = _bg(g, base.astype(np.float32), sx, sy)
    paper = np.abs(g - loc) < 30                                   # 和「同列附近」的紙比，不和全張中位數比
    ref = (base & paper).astype(np.float32)
    Bg, den = _bg(g, ref, sx, sy)
    C = (ch & ~lines & paper).astype(np.float32)
    gs = cv2.GaussianBlur(g * C, (0, 0), 3) / np.maximum(cv2.GaussianBlur(C, (0, 0), 3), 1e-3)
    dev = (gs - Bg) * C * (den > 0.05)
    return dev, C, Z


def lumfix(orig, removed, paper_mask, thr=1.5, cap=20):
    """回傳 (修正後 uint8, 修正量)。只調低頻亮度，紙紋保留；只改紙面範圍內。"""
    dev, C, Z = paper_dev(orig, removed, paper_mask)
    corr = np.where(np.abs(dev) > thr, dev, 0)
    corr = cv2.GaussianBlur(corr, (0, 0), 1.2) * np.clip(cv2.GaussianBlur(C, (0, 0), 1.2) * 1.5, 0, 1)
    corr = np.clip(corr, -cap, cap) * Z
    out = np.clip(np.round(removed.astype(np.float32) - corr[..., None]), 0, 255).astype(np.uint8)
    return out, corr


def revert_nontext(orig, removed, zone_mask, grow=13, frame_area=2000):
    """去英文改過、但原卡附近（grow/2 px 內）根本沒有字的像素 → 還原成原卡；大面積的深黑框／彩色框（連通塊 ≥ frame_area）
    不可能有字 → 改過的也還原。用在「整塊替換」的補法（同版型中位數、boxfill 大範圍）之後：
    2026-12-16 Outer Rim 資料庫牌 v3 用這步修掉文字框圓角被貼黑塊、按鈕上方亮斑（明顯斑 225 → 48）。
    注意：字母、句中圖示都小於 frame_area，不會被還原（曾用「深黑一律還原」把英文圖示還原回去）。
    回傳 (修正後 uint8, 還原的像素數)。"""
    O = orig; R = removed.copy(); Z = zone_mask.astype(bool)
    g = O[:, :, :3].min(2).astype(np.uint8); bg = cv2.medianBlur(g, 31).astype(int)
    t = (((bg - g.astype(int)) > 25) & Z).astype(np.uint8)
    t = cv2.morphologyEx(t, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    T = cv2.dilate(t, np.ones((grow, grow), np.uint8)).astype(bool)
    ch = (R.astype(int) != O.astype(int)).any(2)
    keep = Z & ~T & ch
    hsv = cv2.cvtColor(O[:, :, :3], cv2.COLOR_BGR2HSV)
    fr = ((O[:, :, :3].max(2) < 60) | (hsv[..., 1] > 120)).astype(np.uint8)
    n, l, st, _ = cv2.connectedComponentsWithStats(fr, 8)
    big = np.isin(l, [i for i in range(1, n) if st[i, 4] >= frame_area])
    big = cv2.dilate(big.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    Zd = cv2.dilate(Z.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
    keep |= big & Zd & ch
    R[keep] = O[keep]
    return R, int(keep.sum())


if __name__ == '__main__':
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from imgio import imread, imwrite
    o, r, zj, outp = sys.argv[1:5]
    O = imread(o)[:, :, :3]; R = imread(r)[:, :, :3]
    Z = np.zeros(O.shape[:2], bool)
    for z in json.load(open(zj, encoding='utf-8')):
        if z.get('kind') in ('ink', 'paper', 'box'):
            Z[z['y0']:z['y1'], z['x0']:z['x1']] = True
    out, corr = lumfix(O, R, Z)
    imwrite(outp, out)
    print(dict(px=int((np.abs(corr) >= 1).sum()), max=round(float(np.abs(corr).max()), 1)))
