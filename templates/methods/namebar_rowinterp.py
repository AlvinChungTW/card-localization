# -*- coding: utf-8 -*-
"""
名字條逐列內插（去英文方法：淺色名字條上的深色字；名字條有橫向掃描條紋＋上下漸層）

為什麼：平塗一個矩形會讓字的上緣、下伸筆畫（p、y）留下黑色碎塊；boxfill 會留下矩形邊界。
做法：清除範圍＝實際筆畫範圍各邊外擴 10px，並限制在名字條內部（上下框之間、左右框之內）；
每一列從清除範圍左右兩側「乾淨的名字條」各取一段（seg px）中位數，線性補過去。
取樣時排除有彩度的像素（max-min ≥ chroma_max，例：名字條角落的黃色短條），否則顏色會被拉成一條線。

usage: py namebar_rowinterp.py <轉正原圖.png> <輸出.png> x0 y0 x1 y1 bx0 bx1
    x0 y0 x1 y1：清除範圍（頁面座標）；bx0 bx1：名字條內部左右邊界（取樣不超出）
函式：rowinterp(img, x0, y0, x1, y1, bx0, bx1, seg=16, chroma_max=30) → 新圖（只改清除範圍）
用完照 SKILL「驗證」：GIMP 貼上後逐像素比對、清除範圍外改變 0、ghost_scan 掃字影、放大目視名字條。
"""
import sys, os
import numpy as np, cv2


def rowinterp(img, x0, y0, x1, y1, bx0, bx1, seg=16, chroma_max=30):
    out = img.copy(); Of = img.astype(np.float32)
    tt = np.linspace(0, 1, x1 - x0 + 2)[1:-1][:, None]
    for r in range(y0, y1):
        Ls = Of[r, max(bx0, x0 - 2 - seg):x0 - 2]; Rs = Of[r, x1 + 2:min(bx1, x1 + 2 + seg)]
        Ls = Ls[Ls.max(axis=1) - Ls.min(axis=1) < chroma_max]; Rs = Rs[Rs.max(axis=1) - Rs.min(axis=1) < chroma_max]
        if not len(Ls) and not len(Rs): continue
        lv = np.median(Ls if len(Ls) else Rs, axis=0); rv = np.median(Rs if len(Rs) else Ls, axis=0)
        out[r, x0:x1] = np.clip(lv * (1 - tt) + rv * tt, 0, 255).round().astype(np.uint8)
    return out


if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    x0, y0, x1, y1, bx0, bx1 = map(int, sys.argv[3:9])
    im = cv2.imdecode(np.fromfile(src, np.uint8), cv2.IMREAD_COLOR)
    out = rowinterp(im, x0, y0, x1, y1, bx0, bx1)
    cv2.imencode(os.path.splitext(dst)[1], out)[1].tofile(dst)
    print('changed px', int((np.abs(out.astype(int) - im.astype(int)).max(axis=2) > 0).sum()))
