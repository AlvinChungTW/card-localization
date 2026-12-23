# -*- coding: utf-8 -*-
"""
interior_angle.py — 用「卡片內部的長直線」量轉正後的殘差，修正角度（卡牌流程第 3 步之後）

為什麼：有些掃描的卡片外框磨損、有黑影或被掃描器斜切，外框量到的殘差 ≤0.05°，但印刷內容還歪 0.1～0.4°。
所以轉正後再用卡片內部最強的幾條水平直線（名稱列、文字框邊）量一次（次像素邊緣＋直線擬合），以內部角度為準。

1) 量：py interior_angle.py measure <pages_deskew 資料夾> <out_interior.json>
   先對轉正後的頁面跑 find_cards2.py 找卡，再對每張卡找內部最強的 5 條水平邊，各自擬合角度，取中位數。
   印出每張卡的外框殘差（contour）和內部殘差（med）。
1b) 卡片沒有長直線可量（星空底、框線細又斷、只有文字）時，改用文字行：
   py interior_angle.py text <pages_deskew 資料夾> <out_interior.json>
   取亮（或暗）而低彩度、成行的文字像素，把座標投影到各角度做直方圖（不重新取樣影像，沒有「0° 最銳利」的偏差），
   固定寬度高斯平滑後比尖銳度。卡片切成幾條水平帶各量一次、取中位數：大字（數值）和小字在不同高度、
   整張一起算會被帶偏（2026-12-23 星河交匯小型擴充卡牌：整張 0.07°、分帶 0.00°）。輸出格式同 measure，可直接 apply。
2) 套用：py interior_angle.py apply <angles.json（轉正時用的角度）> <out_interior.json> [門檻，預設 0.04]
   內部殘差超過門檻的卡，角度加上殘差（備份原檔成 angles_contour.json），列出要重轉的頁。
   之後用 restore_page() 還原原始頁、以新角度**從原圖重轉**（不要在轉過的圖上再轉，畫質會變差）。
角度慣例同 find_cards2.py：正值＝視覺順時針歪，GIMP 轉 -angle。
"""
import sys, os, json, shutil, subprocess
import numpy as np, cv2

HERE = os.path.dirname(os.path.abspath(__file__))


def edge_angle(g, x0, x1, y0, y1, thr=12):
    """g[y0:y1] 這一帶裡最強的水平邊：每 3 欄找次像素邊緣位置，直線擬合（剔除離群）→ (角度°, 採用點數)"""
    xs, ys = [], []
    for x in range(x0, x1, 3):
        col = g[y0:y1, x - 2:x + 3].mean(axis=1)
        col = np.convolve(col, np.ones(3) / 3, 'same')
        d = np.abs(np.diff(col))[1:-1]
        if not len(d): continue
        i = int(np.argmax(d))
        if d[i] > thr and 0 < i < len(d) - 1:
            a, b, c = d[i - 1], d[i], d[i + 1]; den = a - 2 * b + c
            off = 0.5 * (a - c) / den if den != 0 else 0
            xs.append(x); ys.append(y0 + 1 + i + 0.5 + off)
    xs = np.array(xs, float); ys = np.array(ys, float)
    if len(xs) < 20: return 0.0, 0
    for _ in range(4):
        k, b = np.polyfit(xs, ys, 1); r = ys - (k * xs + b); m = np.abs(r) < 1.0
        if m.sum() < 20: break
        xs, ys = xs[m], ys[m]
    return float(np.degrees(np.arctan(k))), len(xs)


def measure(pages_dir, out_json):
    # find_cards2 會把 mask_pN_K.png 寫在輸出 json 旁邊：放進獨立的子資料夾，
    # 免得蓋掉同資料夾裡「原圖」的遮罩（之後 restore_page → deskew_page 重轉要用原圖遮罩；2026-12-23 踩過）
    tdir = os.path.join(os.path.dirname(os.path.abspath(out_json)), '_interior_cards')
    os.makedirs(tdir, exist_ok=True)
    tmp = os.path.join(tdir, 'cards.json')
    subprocess.run([sys.executable, os.path.join(HERE, 'find_cards2.py'), pages_dir, tmp], check=True, capture_output=True)
    B = json.load(open(tmp))
    out = {}
    for b in sorted(B, key=lambda b: (int(b['page']), b['bbox'][1] // 500, b['bbox'][0])):
        x, y, w, h = b['bbox']
        im = cv2.imdecode(np.fromfile(os.path.join(pages_dir, f"page_{b['page']}.png"), np.uint8), cv2.IMREAD_GRAYSCALE)
        g = im.astype(float)[y:y + h, x:x + w]
        prof = np.abs(np.diff(g[:, 40:w - 40].mean(axis=1))); prof[:60] = 0; prof[-60:] = 0
        res = []
        for _ in range(5):
            i = int(np.argmax(prof)); prof[max(0, i - 25):i + 25] = 0
            a, n = edge_angle(g, 40, w - 40, max(0, i - 10), i + 12)
            if n > min(120, w // 8): res.append(round(a, 3))
        med = float(np.median(res)) if res else 0.0
        out[f"{b['page']}_{b['idx']}"] = dict(page=b['page'], bbox=b['bbox'], contour=b['angle'], interior=res, med=round(med, 3))
    json.dump(out, open(out_json, 'w'), indent=1)
    print(len(out), 'cards; max|interior med|', max(abs(v['med']) for v in out.values()), 'max|contour|', max(abs(v['contour']) for v in out.values()))
    for k, v in out.items():
        if abs(v['med']) > 0.05 or abs(v['contour']) > 0.06:
            print('  ', k, 'contour', v['contour'], 'interior med', v['med'], v['interior'])


def _gsm(p, s):
    k = np.arange(-int(4 * s), int(4 * s) + 1); k = np.exp(-k ** 2 / (2 * s * s)); return np.convolve(p, k / k.sum(), 'same')


def text_resid(bgr, dark=False, rng=0.8):
    """文字行的殘差角度（度；正值＝內容視覺順時針歪，和 find_cards2 同慣例，apply 時加到角度上）。
    取低彩度、成行的文字像素（亮字或 dark=True 時取暗字），座標投影到各角度做直方圖比尖銳度。像素太少回傳 None。"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV); g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.int16)
    if dark: g = 255 - g
    g[hsv[..., 1] > 60] = 0
    c = cv2.morphologyEx((g > 150).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((1, 9), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(c)
    keep = np.isin(lab, [i for i in range(1, n) if st[i, 2] >= 40 and st[i, 3] <= 40])   # 成行（夠寬）、不太高（大字、插圖不算）
    h, w = g.shape; ys, xs = np.nonzero(keep & (g > 150))
    if len(xs) < 400: return None
    wt = g[ys, xs].astype(float) - 150; xs = xs - w / 2; ys = ys - h / 2
    A = np.arange(-rng, rng + 1e-4, 0.01); out = []
    for t in A:
        r = np.radians(t); yp = -xs * np.sin(r) + ys * np.cos(r)
        hst, _ = np.histogram(yp, bins=np.arange(-h / 2 - 20, h / 2 + 20, 0.25), weights=wt); out.append((_gsm(hst, 2.8) ** 2).sum())
    out = np.array(out); i = int(np.argmax(out))
    if 0 < i < len(A) - 1:
        a, b, c_ = out[i - 1], out[i], out[i + 1]; t = float(A[i] + 0.5 * (a - c_) / (a - 2 * b + c_) * 0.01)
    else: t = float(A[i])
    return t


def measure_text(pages_dir, out_json, dark=False, band=240):
    tdir = os.path.join(os.path.dirname(os.path.abspath(out_json)), '_interior_cards')
    os.makedirs(tdir, exist_ok=True); tmp = os.path.join(tdir, 'cards.json')
    subprocess.run([sys.executable, os.path.join(HERE, 'find_cards2.py'), pages_dir, tmp], check=True, capture_output=True)
    B = json.load(open(tmp)); out = {}
    for b in sorted(B, key=lambda b: (int(b['page']), b['bbox'][1] // 500, b['bbox'][0])):
        x, y, w, h = b['bbox']
        im = cv2.imdecode(np.fromfile(os.path.join(pages_dir, f"page_{b['page']}.png"), np.uint8), cv2.IMREAD_COLOR)[y + 30:y + h - 30, x + 30:x + w - 30]
        res = []
        for y0 in range(0, max(1, im.shape[0] - band // 2), band // 2):
            r = text_resid(im[y0:y0 + band], dark)
            if r is not None and abs(r) < 0.75: res.append(round(r, 3))
        med = float(np.median(res)) if res else 0.0
        out[f"{b['page']}_{b['idx']}"] = dict(page=b['page'], bbox=b['bbox'], contour=b['angle'], interior=res, med=round(med, 3), method='text')
    json.dump(out, open(out_json, 'w'), indent=1)
    print(len(out), 'cards (text); max|med|', max(abs(v['med']) for v in out.values()) if out else None)
    for k, v in out.items(): print('  ', k, 'med', v['med'], v['interior'])


def apply(angles_json, interior_json, thr=0.04):
    A = json.load(open(angles_json)); I = json.load(open(interior_json))
    bak = os.path.join(os.path.dirname(angles_json), 'angles_contour.json')
    if not os.path.exists(bak): shutil.copy(angles_json, bak)
    pages = set()
    for a in A:
        ax = a['bbox'][0] + a['bbox'][2] / 2; ay = a['bbox'][1] + a['bbox'][3] / 2
        cand = [k for k in I if str(I[k]['page']) == str(a['page'])]
        if not cand: continue
        k = min(cand, key=lambda k: (I[k]['bbox'][0] + I[k]['bbox'][2] / 2 - ax) ** 2 + (I[k]['bbox'][1] + I[k]['bbox'][3] / 2 - ay) ** 2)
        if abs(I[k]['med']) > thr:
            a['angle'] = round(a['angle'] + I[k]['med'], 3); a['note'] = 'interior'; pages.add(str(a['page']))
    json.dump(A, open(angles_json, 'w'), indent=1)
    print('pages to redo (restore_page → deskew_page):', sorted(pages, key=int))


if __name__ == '__main__':
    if sys.argv[1] == 'measure': measure(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'text': measure_text(sys.argv[2], sys.argv[3], '--dark' in sys.argv)
    elif sys.argv[1] == 'apply': apply(sys.argv[2], sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else 0.04)
    else: raise SystemExit(__doc__)
