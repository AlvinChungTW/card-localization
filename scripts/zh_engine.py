"""
zh_engine.py — 中文排字引擎（本機 Python，用 PIL 量字寬；與 GIMP 實測只差 0～1 px）

用法：
    import sys; sys.path.insert(0, r'<skill>/scripts')
    from zh_engine import Engine
    eng = Engine(styles=ST, icons=ICON_META)          # ST：樣式表；ICON_META：{icon_id: {file, w, h}}
    items, size = eng.layout_block(paragraphs, cx, maxw, top, bottom, anchor_y, 'centre')
    items += [eng.single_line('卡名', 'name', cx, cy, max_w=560)]

樣式表 ST（每個版型一份，寫在版型設定裡，不要寫死在引擎）：
    ST = dict(
        rule  = dict(weight='Regular', size=32, color='#1c1c24'),   # 一般規則字（size 是起始最大值）
        label = dict(weight='Bold',    size=32, color='#0e0f18'),   # [b]…[/b] 粗體標籤
        head  = dict(weight='Bold',    size=24, color='#1a1b28'),   # [h]…[/h] 小標題（固定字級）
        quote_color = '#2e2e36',                                     # [i]…[/i] 斜體台詞的顏色（不可淡）
        name  = dict(weight='Black',   size=34, color='#16192b'),   # 其他任意角色：卡名、標籤…
    )

翻譯稿標記（content.json 的字串）：
    [b]…[/b] 粗體   [i]…[/i] 斜體   [h]…[/h] 小標題   {icon_id} 圖示   | 允許換行的斷詞點
    [c=#rrggbb]…[/c] 段內換色（例：規則書的紅字修訂、藍字擴充規則；優先於斜體的 quote_color）
    只在 | 處換行；數字、圖示＋數字、粗體標籤要寫在同一個詞內（不要在中間放 |）。

輸出 item 格式（GIMP 端 R_render 直接吃）：
    {'cx': 中心x, 'cy': 中心y, 'segs': [ {type:'text', text, font, weight, size, color, italic},
                                          {type:'icon', id, file, pad} ]}
"""
import os, re, glob
from PIL import ImageFont

FONT_FILES = ('NotoSansTC-VF.ttf', 'NotoSansTC-VF.otf', 'NotoSansTC-VariableFont_wght.ttf')


def find_cjk_font():
    """找思源黑體 Noto Sans TC 可變字型（7 種字重）。
    順序：環境變數 CARD_LOC_FONT（字型檔完整路徑）→ Windows／macOS／Linux 常見字型資料夾。
    GIMP 端用字型家族名稱「Noto Sans TC」，所以要裝家族名稱是 Noto Sans TC 的版本（不是 Noto Sans CJK TC）。"""
    env = os.environ.get('CARD_LOC_FONT')
    if env and os.path.isfile(env):
        return env
    home = os.path.expanduser('~')
    dirs = [os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts'),
            os.path.join(os.environ.get('LOCALAPPDATA', os.path.join(home, 'AppData', 'Local')), 'Microsoft', 'Windows', 'Fonts'),
            os.path.join(home, 'Library', 'Fonts'), '/Library/Fonts',
            os.path.join(home, '.local', 'share', 'fonts'), os.path.join(home, '.fonts'),
            '/usr/share/fonts', '/usr/local/share/fonts']
    for d in dirs:
        for n in FONT_FILES:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    for d in dirs[4:]:                                   # Linux 字型常放在子資料夾
        for n in FONT_FILES:
            hit = glob.glob(os.path.join(d, '**', n), recursive=True)
            if hit:
                return hit[0]
    raise FileNotFoundError('找不到 Noto Sans TC 可變字型（%s）。請安裝字型，或設定環境變數 CARD_LOC_FONT 指向字型檔。'
                            % ' / '.join(FONT_FILES))


try:
    VF_DEFAULT = find_cjk_font()                     # 思源黑體 Noto Sans TC 可變字型（7 種字重）
except FileNotFoundError:
    VF_DEFAULT = None                                # 建立 Engine 時才報錯，讓不用排字的程式也能 import


def load_font(weight, size, path=None):
    """PIL 字型（可變字型選字重：Regular、Bold、Black…）"""
    p = path or VF_DEFAULT or find_cjk_font()
    f = ImageFont.truetype(p, size)
    f.set_variation_by_name(weight)
    return f


CJK_INK = 0.92                                       # 中文字的實際高度 ÷ 字級（Noto Sans TC）
ICON_MAX = 1.15                                      # 圖示放大的上限 ÷ 字級
ITALIC_WIDEN = 1.05                                  # GIMP 斜體是傾斜合成，約寬 5%


class Engine:
    def __init__(self, styles, icons=None, font_path=VF_DEFAULT, icon_gap=2, gimp_family='Noto Sans TC'):
        self.ST = styles
        self.ICON = icons or {}
        self.VF = font_path
        self.gap = icon_gap
        self.family = gimp_family
        self._fc = {}

    # ---------- basics ----------
    def font(self, weight, size):
        k = (weight, size)
        if k not in self._fc:
            f = ImageFont.truetype(self.VF, size)
            f.set_variation_by_name(weight)
            self._fc[k] = f
        return self._fc[k]

    def seg(self, text, st, italic=False, size=None, color=None):
        return dict(type='text', text=text, font=f"{self.family} {st['weight']}", weight=st['weight'],
                    size=size or st['size'], color=color or st['color'], italic=italic)

    def tw(self, text, weight, size, italic=False):
        return self.font(weight, size).getlength(text) * (ITALIC_WIDEN if italic else 1.0)

    def icon_size(self, iid, size, max_h=None):
        """句中（標題旁）圖示跟著字級走 → (w, h, ih)；w、h＝圖層尺寸，ih＝圖示本體高（不含透明邊）。
        icons.json 每筆：w、h（圖層），可另有
          ih   圖示本體高（沒有就當成 h）
          cap  原卡同一行英文的大寫字高（px）→ 本體高／cap＝原卡的圖示與文字比例
          fixed: true  不縮放（已依字級產生的圖示：字型渲染、膠囊）
        規則：本體高＝原卡比例 × 中文字高（CJK_INK × 字級），最多 ICON_MAX × 字級（不撞上下行）；沒有 cap 就和中文字一樣高
        （扁長的圖示改看寬度，避免太寬）。只放大、不縮小：原本就比較大的圖示維持原尺寸。
        max_h：標題框、色條裡可用的高度（上下留邊後），圖示本體不可超過。"""
        m = self.ICON.get(iid, {}); w, h = m.get('w', 30), m.get('h', 30); ih = m.get('ih') or h
        k = 1.0
        if not m.get('fixed') and size:
            glyph = CJK_INK * size
            if m.get('cap'): tgt = min(ih / m['cap'] * glyph, ICON_MAX * size)
            else: tgt = min(glyph, glyph * 1.6 * ih / max(w - (h - ih), 1))
            k = max(1.0, tgt / ih)
        if max_h and ih * k > max_h: k = max_h / ih
        return max(1, round(w * k)), max(1, round(h * k)), ih * k

    def icon_w(self, iid, size=None):
        return self.icon_size(iid, size)[0] + 2 * self.gap

    # ---------- tokenising / wrapping ----------
    def tokens(self, par, base, size, icon_max_h=None):
        """par: marked-up paragraph; base: style key for plain text; returns unbreakable chunks."""
        out, bold, ital, head, colr = [], False, False, False, None
        for part in re.split(r'(\[b\]|\[/b\]|\[h\]|\[/h\]|\[i\]|\[/i\]|\[c=#[0-9a-fA-F]{6}\]|\[/c\]|\{[\w\-#]+\}|\|)', par):
            if part.startswith('[c=#'): colr = part[3:-1]; continue
            if part == '[/c]': colr = None; continue
            if part in ('[b]', '[/b]'): bold = part == '[b]'; continue
            if part in ('[h]', '[/h]'): head = part == '[h]'; continue
            if part in ('[i]', '[/i]'): ital = part == '[i]'; continue
            if part == '|': out.append(dict(kind='brk')); continue
            if not part: continue
            m = re.fullmatch(r'\{([\w\-#]+)\}', part)
            if m:
                iw, ih_, ink = self.icon_size(m.group(1), self.ST['head']['size'] if head else size, icon_max_h)
                out.append(dict(kind='icon', id=m.group(1), w=iw + 2 * self.gap, iw=iw, ih=ih_, ink=ink, limited=bool(icon_max_h and ink >= icon_max_h - 0.5))); continue
            st = self.ST['head'] if head else (self.ST['label'] if bold else self.ST[base])
            sz = st['size'] if head else size
            out.append(dict(kind='text', text=part, st=st, italic=ital, size=sz, w=self.tw(part, st['weight'], sz, ital), col=colr))
        chunks, cur = [], []
        for t in out + [dict(kind='brk')]:
            if t['kind'] == 'brk':
                if cur: chunks.append(dict(parts=cur, w=sum(x['w'] for x in cur)))
                cur = []
            else:
                cur.append(t)
        return chunks

    @staticmethod
    def wrap(chunks, maxw):
        lines, cur, w = [], [], 0.0
        for c in chunks:
            if cur and w + c['w'] > maxw:
                lines.append(cur); cur, w = [], 0.0
            cur.append(c); w += c['w']
        if cur: lines.append(cur)
        return lines

    def balanced(self, chunks, maxw):
        """same line count as greedy wrapping, but lines as even as possible (looks like the original centred text)"""
        n = len(self.wrap(chunks, maxw)); lo, hi = 0.4 * maxw, maxw
        for _ in range(24):
            mid = (lo + hi) / 2
            if len(self.wrap(chunks, mid)) == n and max(c['w'] for c in chunks) <= mid: hi = mid
            else: lo = mid
        return self.wrap(chunks, hi)

    def line_segs(self, line, quote_color=None):
        segs = []
        for c in line:
            for t in c['parts']:
                if t['kind'] == 'icon':
                    segs.append(dict(type='icon', id=t['id'], file=self.ICON.get(t['id'], {}).get('file', t['id'] + '.png'), pad=self.gap,
                                     w=t['iw'], h=t['ih'], ink=round(t['ink'], 1), **({'limited': True} if t.get('limited') else {})))      # 圖層尺寸寫進 plan：換行、預覽、GIMP 用同一個數字
                    continue
                col = t.get('col') or (quote_color if (t['italic'] and quote_color) else t['st']['color'])
                if (segs and segs[-1]['type'] == 'text' and segs[-1]['color'] == col
                        and segs[-1]['italic'] == t['italic'] and segs[-1]['size'] == t['size']
                        and segs[-1]['weight'] == t['st']['weight']):          # 粗細不同（[b] 標籤）不合併
                    segs[-1]['text'] += t['text']
                else:
                    segs.append(self.seg(t['text'], t['st'], t['italic'], t['size'], col))
        return segs

    def width_of(self, segs):
        return sum((s['w'] + 2 * s.get('pad', 0) if 'w' in s else self.icon_w(s['id'])) if s['type'] == 'icon' else self.tw(s['text'], s['weight'], s['size'], s.get('italic'))
                   for s in segs)

    # ---------- layout ----------
    def layout_block(self, pars, cx, maxw, top_limit, bottom_limit, anchor, mode='centre',
                     base='rule', base_size=None, min_size=22, italic_delta=2, leading=1.38, par_gap=0.45, balance=True):
        """
        Paragraph block: tries the LARGEST size first (base_size, default = style size) and shrinks until the
        block fits between top_limit and bottom_limit. Paragraphs starting with [i] are italic flavour text:
        italic_delta px smaller, coloured ST['quote_color'] (dark — never pale).
        mode 'centre': block centred on anchor; 'top': first line top at anchor.
        balance=True：平衡換行（置中的卡牌文字）；False：一般換行、每行排滿（靠左的書本內文）
        returns (items, size_used)
        """
        size = base_size or self.ST[base]['size']
        qc = self.ST.get('quote_color')
        while True:
            qsize = max(size - italic_delta, min_size)
            rows = []
            for pi, par in enumerate(pars):
                isq = par.startswith('[i]'); sz = qsize if isq else size
                ch_ = self.tokens(par, base, sz)
                for li, l in enumerate(self.balanced(ch_, maxw) if balance else self.wrap(ch_, maxw)):
                    rows.append(dict(segs=self.line_segs(l, qc), size=sz, gap=(round(sz * par_gap) if li == 0 and pi > 0 else 0)))
            ys, yy = [], 0.0
            for r in rows:
                yy += r['gap']; ys.append(yy + r['size'] / 2); yy += round(r['size'] * leading)
            total = yy - (round(rows[-1]['size'] * leading) - rows[-1]['size'])
            y0 = anchor - total / 2 if mode == 'centre' else anchor
            y0 = min(max(y0, top_limit), bottom_limit - total)
            if (y0 >= top_limit and y0 + total <= bottom_limit) or size <= min_size:
                break
            size -= 1
        return [dict(cx=cx, cy=y0 + y, segs=r['segs']) for r, y in zip(rows, ys)], size

    def single_line(self, markup, style, cx, cy, max_w=None, min_size=18, italic=False, icon_max_h=None):
        """one-line item (titles, names, tabs, buttons): shrinks until it fits max_w。icon_max_h：色條／標題框高減上下邊距"""
        size = self.ST[style]['size']
        while True:
            if any(t in markup for t in ('[b]', '[i]', '[h]', '[c=', '{')):
                segs = self.line_segs([c for c in self.tokens(markup.replace('|', ''), style, size, icon_max_h)])
            else:
                segs = [self.seg(markup, self.ST[style], italic, size)]
            if max_w is None or self.width_of(segs) <= max_w or size <= min_size:
                return dict(cx=cx, cy=cy, segs=segs)
            size -= 1


def uniform(sizes):
    """same template / same zone → one size where possible: use the smallest fitted size of the group"""
    return min(sizes)
