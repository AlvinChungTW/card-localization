"""Readability pass: measure the background behind every text segment of a plan and darken (or lighten)
its colour until the WCAG contrast target is met. Rule text >= 7:1, italic >= 6:1.
usage (as module): contrast_pass(plan, bg_lookup, font_fn) -> report list
  bg_lookup(key, pc, item, x0, y0, x1, y1) -> RGB median of the cleaned background in that box
"""
import numpy as np

def _lin(c):
    c = np.asarray(c, float) / 255.0
    return np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)

def lum(rgb):
    l = _lin(rgb); return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2]

def ratio(a, b):
    la, lb = lum(a), lum(b); return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)

hex2rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
rgb2hex = lambda c: '#%02x%02x%02x' % tuple(int(round(v)) for v in c)

def fix_colour(col_hex, bg, target, allow_flip=False):
    """
    往原本的方向加深（深色字→更黑、淺色字→更白），直到達到 target。
    使用者 2026-12-05 指定：字色要和原卡一致。達不到 target 時，預設停在該方向的極值（純黑／純白），
    **不翻成相反色**（舊版會把紅色標題列上的深色字翻成白字，和原卡設計不一致）。
    allow_flip=True 才在達不到時改用黑白中對比較高者（只在使用者同意時用）。
    """
    c = np.array(hex2rgb(col_hex), float); bg = np.asarray(bg, float)
    if ratio(c, bg) >= target: return col_hex, ratio(c, bg)
    dark_text = lum(c) < lum(bg)
    for t in np.linspace(0, 1, 101):
        cc = c * (1 - t) if dark_text else c + (255 - c) * t
        if ratio(cc, bg) >= target: return rgb2hex(cc), ratio(cc, bg)
    ext = np.zeros(3) if dark_text else np.full(3, 255.0)
    if not allow_flip: return rgb2hex(ext), ratio(ext, bg)
    blk, wht = np.zeros(3), np.full(3, 255.0)
    cc = blk if ratio(blk, bg) >= ratio(wht, bg) else wht
    return rgb2hex(cc), ratio(cc, bg)

def seg_width(s, font_fn, icon_w):
    if s['type'] == 'icon': return (s['w'] if 'w' in s else icon_w(s)) + 2 * s.get('pad', 0)
    return font_fn(s['weight'], s['size']).getlength(s['text']) * (1.05 if s.get('italic') else 1)

def contrast_pass(plan, bg_lookup, font_fn, icon_w, t_rule=7.0, t_ital=6.0, allow_flip=False):
    report = []
    for key, pc in plan.items():
        for it in pc['items']:
            total = sum(seg_width(s, font_fn, icon_w) for s in it['segs'])
            hmax = max([s['size'] for s in it['segs'] if s['type'] == 'text'] or [20])
            x0 = it['cx'] - total / 2; x1 = it['cx'] + total / 2
            y0 = it['cy'] - hmax * 0.6; y1 = it['cy'] + hmax * 0.6
            bg = bg_lookup(key, pc, it, x0, y0, x1, y1)
            for s in it['segs']:
                if s['type'] != 'text': continue
                tgt = t_ital if s.get('italic') else t_rule
                before = ratio(hex2rgb(s['color']), bg)
                s['color'], after = fix_colour(s['color'], bg, tgt, allow_flip)
                report.append((key, it.get('role', ''), s['text'][:8], round(before, 1), round(after, 1)))
    return report
