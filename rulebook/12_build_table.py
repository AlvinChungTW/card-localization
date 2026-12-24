# -*- coding: utf-8 -*-
# blocks_v2 + zh_[a-z].json → <工作資料夾>/table.json（給 scripts/translation_table.py export 產生翻譯對照表）
# 沒有譯文的段落（保留原文）照列，備註用 book.json 的 keep_note（段落）／keep_note_pages（整頁預設）。
# 給人看的版本（2026-12-24）：符號字型代號 {bp10_22} 依 book.json 的 table_glyph 顯示（"char"＝照寫字母數字、其他字串＝照該字串、
# {hex: 字串} 依字元對照，沒列＝〔圖示〕）；其他 {代號} 換成〔icon_names 名稱〕或〔圖示〕；table_skip（段落 id 或英文全文）不列，
# 用來略過每頁重複的頁尾字樣、製作人員名單。
import json, glob, re
from book import W, NAME, KEEP_NOTE, KEEP_NOTE_PAGES, COLOUR_NOTE, CFG, GLYPH_ICONS, ICON_NAMES
TG = CFG.get('table_glyph', {}); SKIP = set(CFG.get('table_skip', [])); PREF = set(GLYPH_ICONS.values())


def tok(m):
    t = m.group(1); g = re.match(r'([a-z]+)\d+_(\w+)$', t)
    if g and g.group(1) in PREF:
        rule, c = TG.get(g.group(1)), g.group(2)
        if rule == 'char':
            return c                       # 字母數字（頁碼方框「22」）照寫
        if isinstance(rule, dict): return rule.get(c, '〔圖示〕')
        return rule or '〔圖示〕'
    return '〔%s〕' % ICON_NAMES.get(t, '圖示')


def tokens(s): return re.sub(r'\{([\w\-#]+)\}', tok, s)
B = json.load(open(W('blocks_v2.json'), encoding='utf-8'))
ZH = {}
for f in sorted(glob.glob(W('zh_[a-z].json'))): ZH.update(json.load(open(f, encoding='utf-8')))
rows = []
for p, bl in B.items():
    for b in bl:
        if b['id'] in SKIP or b['en'] in SKIP: continue
        en = re.sub(r'\*\*', '', b['en']); en = re.sub(r'\{icon:[^}]*\}', '〔圖示〕', en)
        z = ZH.get(b['id'])
        if z is None:
            note = KEEP_NOTE.get(b['id'], KEEP_NOTE_PAGES.get(p, '保留原文'))
            z = en
        else:
            note = ''
        en, z = tokens(en), tokens(z)
        zc = re.sub(r'\[/?(?:[bihruk])\]', '', z).replace('\t', ' …… ').replace('\n', ' ／ ').replace('⦅', '').replace('⦆', '')
        z = z.replace('⦅', '').replace('⦆', '')
        if '[u]' in z or '[r]' in z or '[k]' in z: note = (note + '；' if note else '') + COLOUR_NOTE
        rows.append(dict(card=p, card_en=NAME, card_zh=NAME, part=b['id'], en=en, zh=z, note=note, ref=b['id'], zh_clean=zc, note_full=note))
T = dict(file=NAME, mode='A', card_pos={p: f'第{p}頁' for p in B}, icon_names={}, rows=rows)
json.dump(T, open(W('table.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('rows', len(rows))
