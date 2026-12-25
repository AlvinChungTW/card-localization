# -*- coding: utf-8 -*-
# PIL 預覽 plan_v2（與 GIMP 排法相同：每行各段量寬後整行置中於 cx，段中心對 cy）→ <工作資料夾>/chk/prev2_pN.png
# 全部頁面目視過再進 GIMP（比 GIMP 快很多）。
# usage: py 11_preview.py 頁碼 [頁碼…]
import json, sys, os
from PIL import Image, ImageDraw
from book import W
from zh_engine import load_font
P = json.load(open(W('plan_v2.json'), encoding='utf-8')); fc = {}
def F(w, s):
    if (w, s) not in fc: fc[(w, s)] = load_font(w, s)
    return fc[(w, s)]
os.makedirs(W('chk'), exist_ok=True)
for p in [int(a) for a in sys.argv[1:]]:
    im = Image.open(W('pages_rm2', f'page_{p}.png')).convert('RGBA'); d = ImageDraw.Draw(im)
    for v in P.values():
        if v['page'] != p: continue
        for it in v['items']:
            parts = []
            for s in it['segs']:
                if s['type'] == 'icon':
                    ic = Image.open(W('icons2', s['file']))
                    if s.get('w') and s.get('h') and (s['w'], s['h']) != ic.size: ic = ic.convert('RGBA').resize((int(s['w']), int(s['h'])), Image.BICUBIC)   # 和 GIMP 端相同
                    parts.append(('i', ic, ic.width + 2 * s.get('pad', 0), s))
                else:
                    f = F(s['weight'], s['size']); parts.append(('t', f, f.getlength(s['text']), s))
            x = it['cx'] - sum(q[2] for q in parts) / 2
            for kind, o, w, s in parts:
                if kind == 'i':
                    im.alpha_composite(o, (int(round(x + s.get('pad', 0))), int(round(it['cy'] - o.height / 2))))
                else:
                    d.text((x, it['cy']), s['text'], font=o, fill=s['color'], anchor='lm')
                x += w
    im.convert('RGB').save(W('chk', f'prev2_p{p}.png'))
