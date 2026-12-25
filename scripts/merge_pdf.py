# -*- coding: utf-8 -*-
"""
合成 PDF（做法見 references/pdf-merge.md）。

一、卡牌（從各檔案的緊密排列成品重排，盡可能排滿）
  py merge_pdf.py cards <輸出資料夾> <輸出檔名主體> [選項] <項目> [<項目> ...]
    項目 = <緊密排列 PNG 前綴>|<緊密排列 layout.json>
           例："…/差事卡/差事卡_中文_v3_緊密排列|…/差事卡/差事卡_中文_v3_緊密排列_layout.json"
           （PNG 是 <前綴>_p1.png、_p2.png …；layout.json 是 pack_cards 寫出的 pack.json）
    --continuous   不同檔案接著排（預設）      --newpage   每個檔案從新的一頁開始
    --rotate auto  橫放每頁放得比較多就橫放（預設） --rotate no  一律直放
    --mixed        直式卡和橫式卡尺寸相同時排在一起：橫式卡順時針轉 90 度變直式（沒加就分成兩份 PDF）
    --margin-mm 5  印表機邊界    --quality 92  JPEG 品質
    --dpi 300      頁面 PNG 沒記 dpi 時用的值（有記的照 PNG 本身）
  - 依卡片尺寸自動分組：大小卡（尺寸差超過 3%）各自輸出一份 PDF，
    檔名 <輸出檔名主體>_<寬>x<高>mm.pdf；只有一組時就是 <輸出檔名主體>.pdf。
  - 每組的格數由卡片尺寸和頁面可用範圍算出（直放、橫放各算最多能放幾張），不固定 3×3 或 2×5。
  - 橫放＝順時針轉 90 度（卡片上緣朝右）；轉 90 度只對調像素，不重新取樣。
  - 驗證：每張卡在新頁面上轉回來要和來源逐點相同；PDF 渲染回來和頁面 PNG 比對；印出每頁 mm 尺寸。

二、一般頁面（規則書、說明書、單一檔案原排列頁）
  py merge_pdf.py pages <輸出.pdf> (--dpi N | --src-pdf <原始PDF>) [--quality 88] <png> [<png> ...]
  - dpi 每個檔案依實際版面算：--src-pdf 會用「PNG 寬 px ÷ 原 PDF 頁寬 (吋)」，不要沿用別的檔案的數字。
"""
import sys, os, glob, json, argparse
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def page_pngs(prefix):
    fs = glob.glob(prefix + '_p*.png')
    fs = [f for f in fs if f[len(prefix) + 2:-4].isdigit()]
    return sorted(fs, key=lambda f: int(f[len(prefix) + 2:-4]))


def png_dpi(f, default=None):
    d = Image.open(f).info.get('dpi')
    if not d:
        if default:                                  # 有些匯出的 PNG 沒記 dpi：用 --dpi 指定的值（應是同一份掃描的解析度）
            print(f'  {os.path.basename(f)} 沒有 dpi 資訊，用 --dpi {default}')
            return default
        raise SystemExit(f'{f} 沒有 dpi 資訊，請用 --dpi 指定')
    v = float(d[0])
    return round(v) if abs(v - round(v)) < 0.01 else v


def verify_pdf(out, page_arrays, dpi):
    import fitz
    d = fitz.open(out)
    assert d.page_count == len(page_arrays), (d.page_count, len(page_arrays))
    for i, (pg, a) in enumerate(zip(d, page_arrays)):
        pix = pg.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72))   # dpi 可以是小數
        r = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3].astype(int)
        if abs(r.shape[0] - a.shape[0]) > 1 or abs(r.shape[1] - a.shape[1]) > 1:
            print(f'  p{i+1} 渲染尺寸 {r.shape} ≠ 頁面 {a.shape}')
            continue
        h, w = min(r.shape[0], a.shape[0]), min(r.shape[1], a.shape[1])   # 小數 dpi 可能差 1px
        r, a = r[:h, :w], a[:h, :w]
        df = np.abs(r - a.astype(int))
        print(f'  p{i+1}  {pg.rect.width*25.4/72:.1f}×{pg.rect.height*25.4/72:.1f}mm  '
              f'誤差平均 {df.mean():.2f}  p99 {np.percentile(df, 99):.0f}')


def save_pdf(out, arrays, dpi, quality):
    ims = [Image.fromarray(a) for a in arrays]
    ims[0].save(out, save_all=True, append_images=ims[1:], resolution=float(dpi), quality=quality)
    print(f'  {out}  {len(ims)} 頁  {os.path.getsize(out)/2**20:.1f} MB  {dpi} dpi')


def cmd_cards(a):
    files = []                                   # (name, layout, pages[np])
    for it in a.items:
        prefix, lj = it.split('|')
        L = json.load(open(lj, encoding='utf-8'))
        fs = page_pngs(prefix)
        assert len(fs) == L['pages'], (prefix, len(fs), L['pages'])
        pages = [np.asarray(Image.open(f).convert('RGB')) for f in fs]
        files.append(dict(name=os.path.basename(prefix), L=L, pages=pages, dpi=png_dpi(fs[0], a.dpi)))
        cw, ch = L['cell']; f = files[-1]
        f['turn'] = a.mixed and cw > ch                  # 橫式卡轉成直式
        f['cell'] = (ch, cw) if f['turn'] else (cw, ch)
    PH, PW = files[0]['pages'][0].shape[:2]
    dpi = files[0]['dpi']
    for f in files:
        h, w = f['pages'][0].shape[:2]               # 不同檔案匯出的 A4 頁可能差 1px（2480×3510／2481×3509）
        assert abs(h - PH) <= 2 and abs(w - PW) <= 2 and f['dpi'] == dpi, (f['name'], '頁面尺寸或 dpi 不同')
    m = round(a.margin_mm / 25.4 * dpi)

    # 依卡片尺寸分組（差 3% 以內同一組）
    groups = []
    for f in files:
        cw, ch = f['cell']
        for g in groups:
            gw, gh = g['ref']
            if abs(cw - gw) <= 0.03 * gw and abs(ch - gh) <= 0.03 * gh:
                g['files'].append(f); break
        else:
            groups.append(dict(ref=(cw, ch), files=[f]))

    for gi, g in enumerate(groups):
        CW = min(f['cell'][0] for f in g['files'])
        CH = min(f['cell'][1] for f in g['files'])
        mm = f'{CW/dpi*25.4:.0f}x{CH/dpi*25.4:.0f}mm'
        out = os.path.join(a.out_dir, a.stem + ('' if len(groups) == 1 else '_' + mm) + '.pdf')
        # 直放、橫放各能放幾張
        pc, pr = (PW - 2 * m) // CW, (PH - 2 * m) // CH
        rc, rr = (PW - 2 * m) // CH, (PH - 2 * m) // CW
        rot = a.rotate == 'auto' and rc * rr > pc * pr
        RW, RH = (CH, CW) if rot else (CW, CH)
        cols, rows = (rc, rr) if rot else (pc, pr)
        per = cols * rows
        if per < 1:
            raise SystemExit(f'卡片 {mm} 大於可列印範圍')
        ox0, oy0 = (PW - cols * RW) // 2, (PH - rows * RH) // 2
        print(f'組 {gi+1}：卡片 {mm}（{CW}×{CH}px），直放每頁 {pc}×{pr}={pc*pr}，橫放 {rc}×{rr}={rc*rr} '
              f'→ {"橫放" if rot else "直放"} {cols}×{rows}，{"接著排" if a.continuous else "每個檔案換頁"}')
        # 切卡
        streams = []
        for f in g['files']:
            cw, ch = f['L']['cell']; cards = []
            w0, h0 = (CH, CW) if f['turn'] else (CW, CH)   # 在來源頁上要切的寬高
            for c in f['L']['cards']:
                pg = f['pages'][c['dst_page'] - 1]
                x, y = c['tx'] + (cw - w0) // 2, c['ty'] + (ch - h0) // 2
                im = pg[y:y + h0, x:x + w0]
                cards.append((f['name'], c['key'], (np.rot90(im, k=-1) if f['turn'] else im).copy()))
            if cw != w0 or ch != h0 or f['turn']:
                print(f'  {f["name"]}：格子 {cw}×{ch} → 置中裁成 {w0}×{h0}' + ('，轉 90 度成直式' if f['turn'] else ''))
            streams.append(cards)
        if a.continuous:
            streams = [[c for s in streams for c in s]]
        # 排版
        arrays, placed = [], []
        for s in streams:
            for P in range(0, len(s), per):
                on = s[P:P + per]
                pg = np.full((PH, PW, 3), 255, np.uint8)
                for i, (n, k, im) in enumerate(on):
                    r, cc = divmod(i, cols)
                    tx, ty = ox0 + cc * RW, oy0 + r * RH
                    pg[ty:ty + RH, tx:tx + RW] = np.rot90(im, k=-1) if rot else im
                    placed.append((len(arrays), tx, ty, im))
                used = (len(on) + cols - 1) // cols
                bw, bh = cols * RW, used * RH
                gap = 6; L1 = max(10, min(ox0, oy0) - gap)
                for k in range(cols + 1):          # 裁切線只畫在四周邊界
                    x = ox0 + k * RW - 1
                    pg[max(0, oy0 - gap - L1):oy0 - gap, x:x + 2] = 0
                    pg[oy0 + bh + gap:oy0 + bh + gap + L1, x:x + 2] = 0
                for k in range(used + 1):
                    y = oy0 + k * RH - 1
                    pg[y:y + 2, max(0, ox0 - gap - L1):ox0 - gap] = 0
                    pg[y:y + 2, ox0 + bw + gap:ox0 + bw + gap + L1] = 0
                arrays.append(pg)
        bad = 0
        for pi, tx, ty, im in placed:
            got = arrays[pi][ty:ty + RH, tx:tx + RW]
            if not np.array_equal(np.rot90(got, k=1) if rot else got, im): bad += 1
        print(f'  {len(placed)} 張卡，{len(arrays)} 頁；逐張比對不同：{bad}')
        save_pdf(out, arrays, dpi, a.quality)
        verify_pdf(out, arrays, dpi)
        if a.keep_png:
            for i, pg in enumerate(arrays):
                Image.fromarray(pg).save(os.path.join(a.keep_png, f'{os.path.splitext(os.path.basename(out))[0]}_p{i+1}.png'), dpi=(dpi, dpi))


def cmd_pages(a):
    if a.src_pdf:
        import fitz
        w_pt = fitz.open(a.src_pdf)[0].rect.width
        w_px = Image.open(a.pngs[0]).size[0]
        dpi = round(w_px / (w_pt / 72), 2)
        print(f'dpi = {w_px}px ÷ {w_pt/72:.3f}in = {dpi}')
    else:
        dpi = a.dpi
    arrays = [np.asarray(Image.open(f).convert('RGB')) for f in a.pngs]
    save_pdf(a.out, arrays, dpi, a.quality)
    verify_pdf(a.out, arrays, dpi)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest='cmd', required=True)
    c = sp.add_parser('cards')
    c.add_argument('out_dir'); c.add_argument('stem'); c.add_argument('items', nargs='+')
    c.add_argument('--newpage', dest='continuous', action='store_false')
    c.add_argument('--continuous', dest='continuous', action='store_true')
    c.set_defaults(continuous=True)
    c.add_argument('--rotate', choices=['auto', 'no'], default='auto')
    c.add_argument('--mixed', action='store_true', help='同尺寸的直式卡、橫式卡排在一起（橫式卡轉 90 度）')
    c.add_argument('--margin-mm', type=float, default=5.0)
    c.add_argument('--quality', type=int, default=92)
    c.add_argument('--dpi', type=float, default=None, help='頁面 PNG 沒有 dpi 資訊時用這個值（例 300）')
    c.add_argument('--keep-png', default=None, help='把排好的頁面 PNG 另存到這個資料夾（驗證用）')
    g = sp.add_parser('pages')
    g.add_argument('out'); g.add_argument('pngs', nargs='+')
    g.add_argument('--dpi', type=float); g.add_argument('--src-pdf')
    g.add_argument('--quality', type=int, default=88)
    a = p.parse_args()
    cmd_cards(a) if a.cmd == 'cards' else cmd_pages(a)
