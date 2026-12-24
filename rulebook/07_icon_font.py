# -*- coding: utf-8 -*-
# 把 PDF 內嵌的「圖示字型」做成可用的字型檔（之後 PIL 可渲染任何大小、透明背景的圖示）→ <工作資料夾>/iconfont/icons_fixed.ttf
# 1) PyMuPDF get_texttrace 取每個圖示字元的 unicode 與 glyph id（只取 ≥ min_pt 的字元：插圖裡的卡面小字不算）
# 2a) 內嵌的是 TrueType／OpenType：子集字型通常沒有 cmap → fontTools 補一個 (3,1) cmap（unicode→glyph）
# 2b) 內嵌的是裸 CFF（Type1C，InDesign 常見），而且常分成很多個子集、甚至兩套圖示字型：
#     每個字元從「它實際使用的那個子集」用 glyph id 取出字形，合併成一個 OTF（CFF 外框）。
#     同一個 unicode 在不同字型裡是不同字形時列出（02 只記字元、不記字型，會用到先出現的那個）。（2026-12-22 異教徒規則書）
# 另外輸出 icon_sheet.png（每個圖示＋unicode），用來填 book.json 的 icon_names。
# 字型名稱由 book.json 的 icon_font 決定（先用 PyMuPDF page.get_fonts() 看名稱）。
import os, io
import pymupdf as fitz
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from PIL import Image, ImageDraw, ImageFont
from book import W, PDF, is_icon_font, MIN_PT
doc = fitz.open(PDF); od = W('iconfont'); os.makedirs(od, exist_ok=True)
got = {}; src = {}; clash = {}
for pg in doc:
    xref_of = {f[3]: f[0] for f in pg.get_fonts()}
    for sp in pg.get_texttrace():
        if not is_icon_font(sp['font']) or sp['size'] < MIN_PT: continue
        fn = sp['font'].split('+')[-1]                                  # texttrace 的字型名稱可能被截斷（UnfathomableIcons-Regula）→ 前綴相符即可
        xr = next((x for n, x in xref_of.items() if n.split('+')[-1].startswith(fn) or fn.startswith(n.split('+')[-1])), None)
        for ch in sp['chars']:
            if ch[0] == 32: continue
            fam = next((n.split('+')[-1] for n in xref_of if n.split('+')[-1].startswith(fn)), fn)
            if ch[0] not in got: got[ch[0]] = ch[1]; src[ch[0]] = (fam, xr, ch[1])
            elif src[ch[0]][0] != fam: clash.setdefault(ch[0], {src[ch[0]][0]}).add(fam)
if not got:
    raise SystemExit('PDF 裡找不到圖示字型（book.json 的 icon_font 是否正確？）')
fixed = os.path.join(od, 'icons_fixed.ttf')
buf0 = doc.extract_font(next(v[1] for v in src.values() if v[1]))[3]
if buf0[:4] in (b'\x00\x01\x00\x00', b'OTTO', b'true'):
    raw = os.path.join(od, 'icons_raw.ttf'); open(raw, 'wb').write(buf0)
    f = TTFont(raw); order = f.getGlyphOrder()
    if 'cmap' not in f:
        f['cmap'] = newTable('cmap'); f['cmap'].tableVersion = 0; f['cmap'].tables = []
    st = CmapSubtable.newSubtable(4); st.platformID = 3; st.platEncID = 1; st.language = 0
    st.cmap = {u: order[g] for u, g in got.items()}
    f['cmap'].tables = [t for t in f['cmap'].tables if not (t.platformID == 3 and t.platEncID == 1)] + [st]
    f.save(fixed)
else:                                                                   # 裸 CFF：逐字取字形，合併成 OTF
    from fontTools.cffLib import CFFFontSet
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.t2CharStringPen import T2CharStringPen
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.agl import UV2AGL
    cache = {}
    def cff_of(xr):
        if xr not in cache:
            cs = CFFFontSet(); cs.decompile(io.BytesIO(doc.extract_font(xr)[3]), None); cache[xr] = cs[0]
        return cache[xr]
    fam_x = {}                                                          # 同一套字型的所有子集（同頁可能有好幾個同名子集）
    for pg in doc:
        for f in pg.get_fonts():
            if is_icon_font(f[3]): fam_x.setdefault(f[3].split('+')[-1], []).append(f[0])
    def find_glyph(u, fam, gid):
        names = [n for n in (UV2AGL.get(u), 'uni%04X' % u, chr(u)) if n]
        best = None
        for xr in dict.fromkeys(fam_x.get(fam, [])):
            top = cff_of(xr); cs = list(top.charset)
            for n in names:
                if n in cs:
                    if cs.index(n) == gid: return top, n
                    best = best or (top, n)
        if best: return best
        # 名稱對不上（Mac 編碼的 U+F8FF＝apple、自訂字形名）→ 用 glyph id 直接取「實際使用的子集」裡的字形（2026-12-24 EUPoP）
        for xr in dict.fromkeys([src[u][1]] + fam_x.get(fam, [])):
            if not xr: continue
            top = cff_of(xr); cs = list(top.charset)
            if 0 < gid < len(cs):
                print('⚠ U+%04X 用 glyph id %d（%s）取字形' % (u, gid, cs[gid])); return top, cs[gid]
        raise SystemExit('找不到圖示字形：%s U+%04X（%s）' % (chr(u), u, fam))
    order = ['.notdef']; cmap = {}; chars = {}; metrics = {'.notdef': (500, 0)}
    p = T2CharStringPen(500, None); chars['.notdef'] = p.getCharString()
    for u, (fam, xr, gid) in sorted(src.items()):
        top, gname = find_glyph(u, fam, gid); g = top.CharStrings[gname]
        bp = BoundsPen(top.CharStrings); g.draw(bp); bb = bp.bounds or (0, 0, 0, 0)
        adv = int(bb[2] + 50); pen = T2CharStringPen(adv, None); g.draw(pen)
        nm = 'u%04X' % u; order.append(nm); cmap[u] = nm; chars[nm] = pen.getCharString(); metrics[nm] = (adv, int(bb[0]))
    fb = FontBuilder(1000, isTTF=False); fb.setupGlyphOrder(order); fb.setupCharacterMap(cmap)
    fb.setupCFF('IconsFixed', {'FullName': 'IconsFixed'}, chars, {})
    fb.setupHorizontalMetrics(metrics); fb.setupHorizontalHeader(ascent=900, descent=-250)
    fb.setupNameTable({'familyName': 'IconsFixed', 'styleName': 'Regular'}); fb.setupOS2(sTypoAscender=900, sTypoDescender=-250, usWinAscent=1000, usWinDescent=300); fb.setupPost()
    fb.save(fixed)
for u, fams in clash.items():
    print('⚠ 同一字元在不同字型是不同圖示：%s U+%04X %s（用 %s 的）' % (chr(u), u, sorted(fams), src[u][0]))
F = ImageFont.truetype(fixed, 90); im = Image.new('RGB', (120 * 12, 130 * ((len(got) + 11) // 12)), 'white'); d = ImageDraw.Draw(im)
for i, u in enumerate(sorted(got)):
    x, y = (i % 12) * 120, (i // 12) * 130
    d.text((x + 10, y + 10), chr(u), font=F, fill='black'); d.text((x + 2, y + 110), hex(u) + ' ' + src[u][0][:5], fill='red')
im.save(os.path.join(od, 'icon_sheet.png')); print(len(got), 'icons →', fixed)
