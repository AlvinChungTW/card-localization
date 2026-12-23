# -*- coding: utf-8 -*-
"""
card_bounds.py — 量卡片在圖上的實際外框（緊密排列 pack_cards 要用「卡片本身」的範圍，不是含留白的裁切範圍）。

為什麼不用最大連通塊：卡片內有接近白色的亮帶（例：步驟卡底部的白色反光）時，卡會被切成上下兩塊，只量到一半
（2026-12-16 Outer Rim 資料庫牌：量到 996px，實際 1054px）；裁切範圍碰到相鄰的卡時又會量太大。
做法：非白像素（任一通道 < 248）佔該列／該欄 > 60% 的列、欄，取「包含卡片中心」那一段連續範圍（容許 25px 空隙：卡內亮帶實測約 16px）。

用法：
    from card_bounds import card_bounds
    x, y, w, h = card_bounds(crop_bgr, centre=(cx, cy))      # centre 預設為圖中心；回傳 crop 內座標
CLI：
    py card_bounds.py <crop.png> [...]     → 每張印出 x y w h
    py card_bounds.py --json <cards.json> <crops資料夾> <out.json>
        cards.json：{key: {x0, y0, page, ...}}（crop 左上角在頁面上的位置）；crop 檔名 <key>.png
        → out.json：[{key, page, x, y, w, h}]（頁面座標，可直接給 pack_cards）
"""
import sys, os, json
import numpy as np


def _run_at(mask1d, c, gap=25):
    idx = np.nonzero(mask1d)[0]
    if not len(idx):
        return None
    runs = np.split(idx, np.nonzero(np.diff(idx) > gap)[0] + 1)
    for r in runs:
        if r[0] <= c <= r[-1]:
            return int(r[0]), int(r[-1])
    r = max(runs, key=len)
    return int(r[0]), int(r[-1])


def card_bounds(img, centre=None, white=248, cover=0.6, gap=25):
    H, W = img.shape[:2]
    cx, cy = centre if centre else (W // 2, H // 2)
    m = img[:, :, :3].min(2) < white
    ry = _run_at(m.mean(1) > cover, cy, gap)
    if ry is None:
        raise RuntimeError('找不到卡片（非白像素太少）')
    y, yb = ry
    rx = _run_at(m[y:yb + 1].mean(0) > cover, cx, gap)
    x, xb = rx
    return x, y, xb - x + 1, yb - y + 1


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from imgio import imread
    a = sys.argv[1:]
    if a and a[0] == '--json':
        cards, folder, outp = a[1:4]
        I = json.load(open(cards, encoding='utf-8')); res = []
        for k, v in I.items():
            x, y, w, h = card_bounds(imread(os.path.join(folder, k + '.png')))
            res.append(dict(key=k, page=v.get('page', 1), x=int(v['x0']) + x, y=int(v['y0']) + y, w=w, h=h))
        json.dump(res, open(outp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        ws = [r['w'] for r in res]; hs = [r['h'] for r in res]
        print('cards', len(res), '| w', min(ws), int(np.median(ws)), max(ws), '| h', min(hs), int(np.median(hs)), max(hs))
    else:
        for p in a:
            print(p, *card_bounds(imread(p)))
