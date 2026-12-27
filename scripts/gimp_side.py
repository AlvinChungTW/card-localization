# -*- coding: utf-8 -*-
"""
gimp_side.py — 在 GIMP 3.2 內執行的函式庫（透過 GIMP MCP 的 call_api 送入）

載入方式（讓 GIMP 直接讀檔執行）：
    call_api("exec", ["pyGObject-console", ["exec(open(r'<SKILL 資料夾>/scripts/gimp_side.py', encoding='utf-8').read(), globals())"]])
GIMP 重開後 Python 環境會清空，要重新載入。之後的呼叫可以直接使用這些函式。

所有修改都包在 undo group 裡（使用者可用 Ctrl+Z 逐步退回），並用 context_push/pop 保護使用者的設定。
顏色一律用 hex（Gegl.Color.new('#rrggbb')）；Gegl 不認得大部分色名，會默默變成青色。
"""
import os, json, math
from gi.repository import Gimp, Gegl, Gio, GLib


# ---------------------------------------------------------------- images & layers
def find_image(path_endswith=None, image_id=None):
    """依檔案路徑或 id 找圖。PDF 匯入後的圖名是「[檔名] (已匯入)」，不能用 get_name() 比對。"""
    for i in Gimp.get_images():
        if image_id is not None and i.get_id() == image_id:
            return i
        if path_endswith and i.get_file() and i.get_file().get_path().endswith(path_endswith):
            return i
    raise RuntimeError('image not found')


def save_png_fast(img, path, compression=1):
    """PNG 匯出（壓縮等級 1、不寫中繼資料）。Gimp.file_save 預設壓縮 9，2480×3210 一頁約 58 秒；這裡約 2 秒（參考手冊 2026-12-08 實測）。
    失敗時退回 Gimp.file_save。"""
    try:
        pe = Gimp.get_pdb().lookup_procedure('file-png-export')
        c = pe.create_config()
        c.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE); c.set_property('image', img)
        c.set_property('file', Gio.File.new_for_path(path)); c.set_property('compression', compression)
        for k in ('include-exif', 'include-iptc', 'include-xmp', 'include-thumbnail', 'include-comment', 'include-color-profile', 'time', 'offs', 'bkgd'):   # phys 要保留：merge_pdf 讀 PNG 的 dpi
            try: c.set_property(k, False)
            except Exception: pass
        r = pe.run(c)
        if r.index(0) == Gimp.PDBStatusType.SUCCESS:
            return True
    except Exception:
        pass
    return Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, img, Gio.File.new_for_path(path), None)


def layer_by_name(im, n):
    """頂層圖層（頁面圖層名是頁碼字串 '1'、'2'…）；頁碼傳數字也可以。"""
    n = str(n)
    for L in im.get_layers():
        if L.get_name() == n:
            return L
    raise RuntimeError('layer not found: %r（頂層圖層：%s）' % (n, [L.get_name() for L in im.get_layers()][:12]))


def export_layer_png(im, layer, path):
    """把一個圖層（PDF 的一頁）輸出成 PNG；用暫時圖，不動原圖，結束後刪除暫時圖。"""
    tmp = Gimp.Image.new(im.get_width(), im.get_height(), Gimp.ImageBaseType.RGB)
    nl = Gimp.Layer.new_from_drawable(layer, tmp)
    tmp.insert_layer(nl, None, 0)
    ok = save_png_fast(tmp, path) if path.lower().endswith('.png') else Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, tmp, Gio.File.new_for_path(path), None)
    tmp.delete()
    return ok


def export_all_pages(im, out_dir):
    """單頁 PDF 的圖層名是檔名：先改名為 '1'。回傳頁名清單。"""
    os.makedirs(out_dir, exist_ok=True)
    Ls = im.get_layers()
    if len(Ls) == 1 and Ls[0].get_name() != '1':
        Ls[0].set_name('1')
    names = []
    for L in im.get_layers():
        export_layer_png(im, L, os.path.join(out_dir, 'page_%s.png' % L.get_name()))
        names.append(L.get_name())
    return names


def restore_page(im, page, src_png):
    """把頁面還原成某張 PNG（例如原始掃描），用於重轉。"""
    L = layer_by_name(im, page)
    im.undo_group_start()
    try:
        pl = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(src_png))
        im.insert_layer(pl, L.get_parent(), im.get_item_position(L))
        pl.set_offsets(0, 0)
        im.merge_down(pl, Gimp.MergeType.CLIP_TO_BOTTOM_LAYER).set_name(str(page))
    finally:
        im.undo_group_end()


def paste_patch(im, page, png, x, y):
    """把本機算好的補丁（不透明 PNG）貼到頁面 (x, y) 並向下合併。去英文、去黑影、標記清字都用這個。"""
    L = layer_by_name(im, page)
    im.undo_group_start()
    try:
        pl = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(png))
        im.insert_layer(pl, L.get_parent(), im.get_item_position(L))
        pl.set_offsets(int(x), int(y))
        im.merge_down(pl, Gimp.MergeType.CLIP_TO_BOTTOM_LAYER).set_name(str(page))
    finally:
        im.undo_group_end()


# ---------------------------------------------------------------- deskew
def _select_mask(im, mask_png, op):
    ml = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(mask_png))
    im.insert_layer(ml, None, 0)
    im.select_item(op, ml)
    im.remove_layer(ml)


def deskew_page(im, page, cards, mask_dir, bgcol='#ffffff'):
    """
    cards：find_cards2.py 的輸出（同一頁的卡）；每張卡用「自己的凸包遮罩」複製、以卡片中心旋轉 -angle。
    GIMP transform_rotate 正角度 = 順時針；測角慣例 atan2（y 向下）正值 = 視覺順時針歪，所以轉 -angle。
    一頁一個 undo group。
    """
    L = layer_by_name(im, page)
    im.undo_group_start(); Gimp.context_push()
    try:
        Gimp.context_set_interpolation(Gimp.InterpolationType.CUBIC)
        Gimp.context_set_transform_resize(Gimp.TransformResize.CLIP)
        Gimp.context_set_transform_direction(Gimp.TransformDirection.FORWARD)
        Gimp.context_set_feather(False); Gimp.context_set_antialias(False)
        dups = []
        for c in cards:
            dup = L.copy()
            if not dup.has_alpha(): dup.add_alpha()      # 頁面用 PNG 載入時沒有透明通道：沒加的話 edit_clear 會填白，後面的卡把前面的卡蓋掉
            im.insert_layer(dup, L.get_parent(), im.get_item_position(L))
            _select_mask(im, os.path.join(mask_dir, c['mask']), Gimp.ChannelOps.REPLACE)
            Gimp.Selection.invert(im); dup.edit_clear(); Gimp.Selection.none(im)
            dups.append((dup, c))
        for c in cards:
            _select_mask(im, os.path.join(mask_dir, c['mask']), Gimp.ChannelOps.ADD)
        Gimp.context_set_foreground(Gegl.Color.new(bgcol))
        L.edit_fill(Gimp.FillType.FOREGROUND)
        Gimp.Selection.none(im)
        rot = []
        for dup, c in dups:
            x, y, w, h = c['bbox']
            r = dup.transform_rotate(math.radians(-c['angle']), False, x + w / 2.0, y + h / 2.0)
            if r is None:
                raise RuntimeError(Gimp.get_pdb().get_last_error())
            rot.append(r)
        merged = L
        for r in reversed(rot):
            merged = im.merge_down(r, Gimp.MergeType.CLIP_TO_BOTTOM_LAYER)
        merged.set_name(str(page))
    finally:
        Gimp.context_pop(); im.undo_group_end()


# ---------------------------------------------------------------- Chinese typesetting
def _page_group(im, page):
    """每頁一個群組「第N頁 中文」，放在該頁圖層正上方（放最上層會蓋到別頁）。"""
    gname = '第%s頁 中文' % page
    for L in im.get_layers():
        if L.get_name() == gname:
            return L
    L = layer_by_name(im, str(page))
    g = Gimp.GroupLayer.new(im, gname)
    im.insert_layer(g, None, im.get_item_position(L))
    return g


def _make_seg(im, parent, s, icon_dir, line_size=None):
    if s['type'] == 'icon':
        fn = s.get('file') or (s.get('name', s.get('id')) + '.png')
        lay = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(os.path.join(icon_dir, fn)))
        im.insert_layer(lay, parent, 0)
        lay.set_name('圖示 ' + str(s.get('id') or s.get('name')))
        if s.get('w') and s.get('h'):                                  # 尺寸由 zh_engine.icon_size 決定（跟著字級、照原卡比例），寫在 plan 裡
            tw, th = int(s['w']), int(s['h'])
        elif line_size and lay.get_height() < 0.75 * line_size:        # 舊 plan（沒有寫尺寸）：放大到字級 80%
            th = round(line_size * 0.8); tw = max(1, int(round(lay.get_width() * th / float(lay.get_height()))))
        else:
            tw, th = lay.get_width(), lay.get_height()
        if (tw, th) != (lay.get_width(), lay.get_height()):
            Gimp.context_push(); Gimp.context_set_interpolation(Gimp.InterpolationType.CUBIC)
            lay.scale(tw, th, False)
            Gimp.context_pop()
        return lay
    f = Gimp.Font.get_by_name(s['font'])
    tl = Gimp.TextLayer.new(im, s['text'], f, float(s['size']), Gimp.Unit.pixel())
    im.insert_layer(tl, parent, 0)
    tl.set_color(Gegl.Color.new(s['color'])); tl.set_antialias(True)
    if s.get('italic'):                                                  # 中文沒有斜體字型：Pango <i> 合成，仍可編輯
        tl.set_markup('<i>' + GLib.markup_escape_text(s['text'], -1) + '</i>')
    o = s.get('outline')                                                 # 描邊（燙金字、白字黑邊）：{width, color}，GIMP 3.2 文字圖層內建，仍可編輯
    if o:
        tl.set_outline(Gimp.TextOutline.STROKE_FILL)
        tl.set_outline_color(Gegl.Color.new(o['color'])); tl.set_outline_width(float(o['width']), Gimp.Unit.pixel())
        tl.set_outline_antialias(True); tl.set_outline_join_style(Gimp.JoinStyle.ROUND)
        tl.set_outline_direction(getattr(Gimp.TextOutlineDirection, o.get('direction', 'OUTER')))
    tl.set_name(s['text'])
    return tl


def render_plan(im, plan, icon_dir, card_local=False):
    """
    plan：{key: {page, name, items:[{cx, cy, segs}], (card_local 時) origin, size, rotated}}
    每行：先建立各段、讀實際寬度，再整行水平置中；圖層中心對齊行中心。
    段落 overlay=True：置中疊在前一段上、不推進也不計入行寬（例：句中膠囊圖示上的可編輯文字）。
    card_local=True：座標是卡片內座標；rotated=True 的半邊在轉正座標排好後換算回頁面並旋轉 180 度（仍是文字圖層）。
    """
    n = 0
    for key, pc in plan.items():
        im.undo_group_start()
        try:
            name = '%s %s' % (key, pc.get('name', '')) + ('（倒轉）' if pc.get('rotated') else '')
            cg = Gimp.GroupLayer.new(im, name)
            im.insert_layer(cg, _page_group(im, pc.get('page', 1)), 0)
            for it in pc['items']:
                ls = max([s['size'] for s in it['segs'] if s['type'] == 'text' and not s.get('overlay')] or [0]) or None
                lays = [(_make_seg(im, cg, s, icon_dir, ls), s.get('pad', 0), s) for s in it['segs']]
                if 'x0' in it:                                   # 靠左的行：以左緣定位（英文字寬 GIMP 與 PIL 略有差異，用中心會讓左緣對不齊）
                    x = float(it['x0'])
                else:
                    x = it['cx'] - sum(l.get_width() + 2 * p for l, p, s in lays if not s.get('overlay')) / 2.0
                prev = None

                def place(l, xr, yr, w, h):
                    if card_local:
                        ox, oy = pc['origin']; W, H = pc['size']
                        if pc.get('rotated'):
                            l.set_offsets(ox + W - (xr + w), oy + H - (yr + h))
                            l.transform_rotate_simple(Gimp.RotationType.DEGREES180, True, 0, 0)
                        else:
                            l.set_offsets(ox + xr, oy + yr)
                    else:
                        l.set_offsets(xr, yr)
                for l, p, s in lays:
                    w, h = l.get_width(), l.get_height()
                    if s.get('overlay') and prev is not None:
                        # overlay：置中疊在前一段（例：膠囊圖示上的文字），不往右推進。要在前一段之後建立，才會在上層
                        px, py, pw, ph = prev
                        place(l, int(round(px + (pw - w) / 2.0)), int(round(it['cy'] - h / 2.0)), w, h); n += 1
                        continue
                    x += p
                    xr, yr = int(round(x)), int(round(it['cy'] - h / 2.0))
                    place(l, xr, yr, w, h); prev = (xr, yr, w, h)
                    x += w + p; n += 1
        finally:
            im.undo_group_end()
    return n


def add_vertical_label(im, parent_group, text, cx, cy, size=24, color='#151515', font='Noto Sans TC Bold'):
    """旋轉的小標記（如 BLANK）改用中文直排：每字一行、置中。cx 要用左右框之間的「內部中心」+1。"""
    f = Gimp.Font.get_by_name(font)
    t = Gimp.TextLayer.new(im, '\n'.join(text), f, float(size), Gimp.Unit.pixel())
    im.insert_layer(t, parent_group, 0)
    t.set_color(Gegl.Color.new(color)); t.set_antialias(True)
    t.set_justification(Gimp.TextJustification.CENTER); t.set_line_spacing(6.0)
    t.set_name('%s（直排）' % text)
    t.set_offsets(int(round(cx - t.get_width() / 2.0)), int(round(cy - t.get_height() / 2.0)))
    return t


def clear_chinese(im):
    for L in list(im.get_layers()):
        if L.is_group():
            im.remove_layer(L)


# ---------------------------------------------------------------- tight packing（緊密排列）
def pack_cards(src, cards, margin_mm=5.0, trim=2, mirror=False, cut_marks=True, layout_json=None):
    """
    把排好中文的成品（src）裡的每張卡，緊密排列（卡與卡之間不留空白）到新圖，方便裁切。
    - cards：依輸出順序排好的 [{key, page, x, y, w, h}]（去英文時的卡片範圍，頁面座標）。
    - 每張卡裁成同一尺寸：寬高取所有卡的最小值再各邊內縮 trim px，以卡片中心裁切
      （掃描的卡大小差幾 px；用最小值，卡片邊緣不會夾白邊）。
    - 頁面大小、解析度同 src；四周留 margin_mm 印表機邊界，整塊置中。
    - 底圖：複製該頁圖層、裁成卡片大小、移到目標位置、向下合併到新頁面。
    - 中文：整個卡片群組（「<key> <卡名>」）複製過去再平移，仍是可編輯的文字圖層。
    - cut_marks：在四周邊界畫裁切線（放在「第N頁 中文」群組內的「裁切線」圖層，可隱藏）。
    - mirror：每排左右反轉（雙面列印的背面用）。
    回傳新圖；layout_json 會寫出每張卡的來源與目標位置，供本機 pack_verify.py 逐像素驗證。
    """
    ok, xres, yres = src.get_resolution()
    PW, PH = src.get_width(), src.get_height()
    CW = min(c['w'] for c in cards) - 2 * trim
    CH = min(c['h'] for c in cards) - 2 * trim
    m = int(round(margin_mm / 25.4 * xres))
    cols, rows = (PW - 2 * m) // CW, (PH - 2 * m) // CH
    per = cols * rows
    if per < 1:
        raise RuntimeError('card larger than printable page')
    ox0, oy0 = (PW - cols * CW) // 2, (PH - rows * CH) // 2
    npages = (len(cards) + per - 1) // per
    dst = Gimp.Image.new(PW, PH, Gimp.ImageBaseType.RGB)
    dst.set_resolution(xres, yres)
    dst.undo_disable()
    Gimp.context_push()
    try:
        Gimp.context_set_foreground(Gegl.Color.new('#ffffff'))
        for p in range(1, npages + 1):                          # 第 1 頁在最下層（同 PDF 匯入的順序）
            pl = Gimp.Layer.new(dst, str(p), PW, PH, Gimp.ImageType.RGB_IMAGE, 100, Gimp.LayerMode.NORMAL)
            dst.insert_layer(pl, None, 0)
            pl.fill(Gimp.FillType.WHITE)
        src_groups = {}
        for L in src.get_layers():
            if L.is_group() and L.get_name().endswith(' 中文'):
                for cg in L.get_children():
                    k_ = cg.get_name().split(' ')[0]
                    if k_.endswith('R'): k_ = k_[:-1]            # 雙向卡倒轉半邊（例 2-15R）歸到同一張卡
                    src_groups.setdefault(k_, []).append(cg)
        out = []
        for i, c in enumerate(cards):
            p, slot = i // per + 1, i % per
            r, col = slot // cols, slot % cols
            if mirror: col = cols - 1 - col
            tx, ty = ox0 + col * CW, oy0 + r * CH
            sx, sy = c['x'] + (c['w'] - CW) // 2, c['y'] + (c['h'] - CH) // 2
            page_layer = layer_by_name(dst, str(p))
            nl = Gimp.Layer.new_from_drawable(layer_by_name(src, str(c['page'])), dst)
            dst.insert_layer(nl, None, dst.get_item_position(page_layer))
            nl.resize(CW, CH, -sx, -sy)
            nl.set_offsets(tx, ty)
            dst.merge_down(nl, Gimp.MergeType.CLIP_TO_BOTTOM_LAYER).set_name(str(p))
            grp = _page_group(dst, p)
            for cg in src_groups.get(str(c['key']), []):
                ng = Gimp.Layer.new_from_drawable(cg, dst)
                dst.insert_layer(ng, grp, 0)
                ng.set_name(cg.get_name())                      # 複製後 GIMP 會加「副本」，改回原名
                ng.transform_translate(tx - sx, ty - sy)
            out.append(dict(key=c['key'], src_page=c['page'], sx=sx, sy=sy, dst_page=p, tx=tx, ty=ty))
        if cut_marks:
            Gimp.context_set_foreground(Gegl.Color.new('#000000'))
            for p in range(1, npages + 1):
                n_on = min(per, len(cards) - (p - 1) * per)
                used_rows = (n_on + cols - 1) // cols
                bw, bh = cols * CW, used_rows * CH
                cl = Gimp.Layer.new(dst, '裁切線 第%d頁' % p, PW, PH, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
                dst.insert_layer(cl, _page_group(dst, p), 0)
                gap = 6; L1 = max(10, min(oy0, ox0) - gap)
                first = True
                def rect(x, y, w, h):
                    nonlocal first
                    dst.select_rectangle(Gimp.ChannelOps.REPLACE if first else Gimp.ChannelOps.ADD, x, y, w, h); first = False
                for k in range(cols + 1):                       # 直線：上下邊界
                    x = ox0 + k * CW - 1
                    rect(x, max(0, oy0 - gap - L1), 2, L1)
                    rect(x, oy0 + bh + gap, 2, L1)
                for k in range(used_rows + 1):                  # 橫線：左右邊界
                    y = oy0 + k * CH - 1
                    rect(max(0, ox0 - gap - L1), y, L1, 2)
                    rect(ox0 + bw + gap, y, L1, 2)
                cl.edit_fill(Gimp.FillType.FOREGROUND)
                Gimp.Selection.none(dst)
    finally:
        Gimp.context_pop()
        dst.undo_enable()
    info = dict(cell=[CW, CH], cols=cols, rows=rows, per_page=per, pages=npages, origin=[ox0, oy0], margin_px=m, cards=out)
    if layout_json:
        json.dump(info, open(layout_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return dst, info


# ---------------------------------------------------------------- export
def export_page_composite(im, page, path):
    """某頁「底圖＋中文群組」合成 PNG。只把這兩個圖層複製到新圖再合併（2026-12-08 參考手冊：原本複製整個圖檔，
    28 頁、3,600 個文字圖層時每頁約 48 秒、會逾時；改成這樣約 6 秒，輸出逐像素相同）。"""
    d = Gimp.Image.new(im.get_width(), im.get_height(), Gimp.ImageBaseType.RGB)
    ok_, xr_, yr_ = im.get_resolution(); d.set_resolution(xr_, yr_)        # 保留 dpi（merge_pdf 要讀 PNG 的 dpi）
    for nm in (str(page), '第%s頁 中文' % page):
        src = [L for L in im.get_layers() if L.get_name() == nm]
        if src:
            nl = Gimp.Layer.new_from_drawable(src[0], d); d.insert_layer(nl, None, 0)
    d.flatten()
    ok = save_png_fast(d, path) if path.lower().endswith('.png') else Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, d, Gio.File.new_for_path(path), None)
    d.delete()
    return ok


def save_xcf(im, path):
    return Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(path), None)


def cleanup_temp_images(keep_ids):
    """測試或校正用的臨時圖用完要刪：它會變成 image_index 0，讓 get_state_snapshot 抓錯圖。"""
    for i in Gimp.get_images():
        if i.get_id() not in keep_ids and i.get_file() is None:
            i.delete()
