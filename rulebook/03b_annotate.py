# -*- coding: utf-8 -*-
# 依 spans.json 把每段英文標上格式（翻譯時看這份，不看 en_pN.txt）→ <工作資料夾>/ann_pN.txt 與 colors.json（每段主色、是否混色）
#   **粗體**、_斜體_、⟨r 紅字⟩ ⟨u 藍字⟩ ⟨k 黑字⟩（只標和整段主色不同的片段）、圖示寫成〔名稱〕
#   段落主色標在括號：[u] 藍、[r] 紅、[k+] 混色
# 字色代號由 book.json 的 color_names 決定（hex → k/r/u/w）；圖示名稱由 icon_names 決定。
import json, re, collections
from book import W, MIN_PT, ICON_NAMES, COLOR_NAMES, is_icon_font, is_heading_font
B = json.load(open(W('blocks_v2.json'), encoding='utf-8')); SP = json.load(open(W('spans.json'), encoding='utf-8'))
colors = {}
for p, bl in B.items():
    spans = [s for s in SP[p] if s[4] >= MIN_PT]
    used = set(); out = []
    for b in bl:
        mine = []
        for li, (x0, y0, x1, y1) in enumerate(b['lines']):
            for si, s in enumerate(spans):
                if si in used: continue
                cx, cy = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
                if x0 - 2 <= cx <= x1 + 2 and y0 - 4 <= cy <= y1 + 4:
                    mine.append((li, s[0], si, s)); used.add(si)
        mine.sort(key=lambda t: (t[0], t[1]))
        cnt = collections.Counter(); txt = ''
        for li, _, _, s in mine: cnt[COLOR_NAMES.get(s[6], s[6])] += len(s[7].strip())
        main0 = cnt.most_common(1)[0][0] if cnt else 'k'
        for li, _, _, s in mine:
            t = s[7]; c = COLOR_NAMES.get(s[6], s[6])
            c = '' if c == main0 else c
            if is_icon_font(s[5]): t = ''.join('〔%s〕' % ICON_NAMES.get('%x' % ord(ch), '?' + '%x' % ord(ch)) for ch in t.strip())
            elif re.search('Bold|SemiBold', s[5]) and not is_heading_font(s[5]) and t.strip(): t = '**' + t.strip() + '** '
            elif 'Italic' in s[5] and t.strip(): t = '_' + t.strip() + '_ '
            if c in ('r', 'u', 'k') and t.strip(): t = '⟨' + c + ' ' + t.strip() + '⟩ '
            if txt and not txt.endswith((' ', '-')) and not t.startswith((' ', ',', '.', ')', ':', ';', '’')): txt += ' '
            txt += t
        txt = re.sub(r'\s+', ' ', txt).strip(); txt = re.sub(r'〕\s*〔', '+', txt)
        for _ in range(8): txt = re.sub(r'⟨(\w) ([^⟩]*)⟩ ⟨\1 ', r'⟨\1 \2 ', txt)
        tot = sum(cnt.values()) or 1
        main = cnt.most_common(1)[0][0] if cnt else 'k'
        mixed = len([c for c, v in cnt.items() if v > 0.02 * tot]) > 1
        colors[b['id']] = dict(main=main, mixed=mixed, cnt=dict(cnt))
        tag = '' if main == 'k' and not mixed else (' [' + main + ('+' if mixed else '') + ']')
        out.append(f"[{b['id']}] ({b['size']}{' H' if b['heading'] else ''}{' C' if b['align'] == 'center' else ''}{tag}) {txt}")
    open(W(f'ann_p{p}.txt'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')
json.dump(colors, open(W('colors.json'), 'w', encoding='utf-8'), ensure_ascii=False)
c = collections.Counter((v['main'], v['mixed']) for v in colors.values()); print(c)
