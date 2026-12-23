# ghost_scan.py — 去英文驗收：找出字影／殘塊（原文筆畫位置在去英文圖上仍偏向文字顏色的地方）。
# 用法：py ghost_scan.py <代號> <轉正原圖.png> <去英文圖.png> [門檻=5]；會在去英文圖的同一個資料夾輸出 ghost_<代號>.png（左原圖、右去英文）逐一目視。
# 已校正：規則書 v1 已知字影抓得到、v2 為 0；卡牌只掃卡片內部（排除卡緣與去黑影區）。被標記處要目視，金屬邊、紙紋常是誤判。
# 字影掃描（不需 PDF 文字層）：原圖 vs 去英文圖
#   筆畫＝兩圖差異大的像素；字影分數＝去英文圖在筆畫位置「往原文字顏色偏」的平均灰階（相對於去英文圖的局部中值）
#   usage: ghost_cards.py <tag> <orig.png> <removed.png> [thr]   → 列出分數 > thr 的區塊、輸出 ghost_<tag>.png 對照
import sys, os, cv2, numpy as np
tag, fo, fr = sys.argv[1:4]; thr = float(sys.argv[4]) if len(sys.argv) > 4 else 5.0
rd = lambda f: cv2.imdecode(np.fromfile(f, np.uint8), 1)
O = rd(fo); R = rd(fr)
go = cv2.cvtColor(O, cv2.COLOR_BGR2GRAY).astype(np.float32); gr = cv2.cvtColor(R, cv2.COLOR_BGR2GRAY).astype(np.float32)
diff = go - gr
hf = np.abs(go - cv2.medianBlur(go.astype(np.uint8), 9).astype(np.float32))
stroke = (np.abs(diff) > 40) & (hf > 20)                   # 文字筆畫：差異大且有清晰邊緣（排除平滑的掃描陰影）
med = cv2.medianBlur(gr.astype(np.uint8), 41).astype(np.float32)
dev = (gr - med) * np.sign(diff)                           # >0：去英文圖在筆畫位置偏向原文字顏色
card = cv2.morphologyEx((gr < 232).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
nc, lc, sc_, _ = cv2.connectedComponentsWithStats(card)
keep = np.zeros(nc, bool); keep[1:] = sc_[1:, 4] > 200000           # 卡片（大塊非白區）
card = cv2.erode(keep[lc].astype(np.uint8), np.ones((61, 61), np.uint8))   # 只掃卡片內部，排除卡緣與去黑影區
stroke &= card > 0
TW, TH = 48, 24                                           # 小區塊計分（字影常只在一行的上半部，整段平均會被稀釋）
H, W = gr.shape; flag = np.zeros((H, W), np.uint8)
for y in range(0, H - TH, TH // 2):
    for x in range(0, W - TW, TW // 2):
        m = stroke[y:y + TH, x:x + TW]
        if m.sum() < 60: continue
        if dev[y:y + TH, x:x + TW][m].mean() > thr: flag[y:y + TH, x:x + TW] = 1
n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(flag, np.ones((9, 9), np.uint8)))
out = []
for i in range(1, n):
    x, y, w, h, a = st[i]
    m = (lab[y:y + h, x:x + w] == i) & stroke[y:y + h, x:x + w]
    if m.sum() < 60: continue
    out.append((round(float(dev[y:y + h, x:x + w][m].mean()), 1), int(m.sum()), [int(x), int(y), int(w), int(h)]))
out.sort(reverse=True)
print(tag, 'ghost regions', len(out))
for o in out[:12]: print('  score', o[0], 'stroke px', o[1], 'box', o[2])
tiles = []
for sc, _, (x, y, w, h) in out[:10]:
    X0, Y0 = max(0, x - 10), max(0, y - 10); X1, Y1 = min(O.shape[1], x + w + 10), min(O.shape[0], y + h + 10)
    t = np.hstack([O[Y0:Y1, X0:X1], np.full((Y1 - Y0, 6, 3), 255, np.uint8), R[Y0:Y1, X0:X1]])
    s = min(1.0, 1200 / t.shape[1], 220 / t.shape[0]); t = cv2.resize(t, None, fx=s, fy=s)
    cv2.putText(t, str(sc), (3, 14), 0, 0.5, (0, 0, 255), 1)
    tiles.append(cv2.copyMakeBorder(t, 2, 2, 0, 1200 - t.shape[1], cv2.BORDER_CONSTANT, value=(70, 70, 70)))
if tiles: cv2.imencode('.png', np.vstack(tiles))[1].tofile(os.path.join(os.path.dirname(os.path.abspath(fr)), f'ghost_{tag}.png'))   # 存在去英文圖旁邊（暫存區），不要掉到目前資料夾
