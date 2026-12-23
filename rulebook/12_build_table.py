# -*- coding: utf-8 -*-
# blocks_v2 + zh_[a-z].json → <工作資料夾>/table.json（給 scripts/translation_table.py export 產生翻譯對照表）
# 沒有譯文的段落（保留原文）照列，備註用 book.json 的 keep_note（段落）／keep_note_pages（整頁預設）。
import json, glob, re
from book import W, NAME, KEEP_NOTE, KEEP_NOTE_PAGES, COLOUR_NOTE
B = json.load(open(W('blocks_v2.json'), encoding='utf-8'))
ZH = {}
for f in sorted(glob.glob(W('zh_[a-z].json'))): ZH.update(json.load(open(f, encoding='utf-8')))
rows = []
for p, bl in B.items():
    for b in bl:
        en = re.sub(r'\*\*', '', b['en']); en = re.sub(r'\{icon:[^}]*\}', '〔圖示〕', en)
        z = ZH.get(b['id'])
        if z is None:
            note = KEEP_NOTE.get(b['id'], KEEP_NOTE_PAGES.get(p, '保留原文'))
            z = en
        else:
            note = ''
        zc = re.sub(r'\[/?(?:[bihruk])\]', '', z).replace('\t', ' …… ').replace('\n', ' ／ ').replace('⦅', '').replace('⦆', '')
        z = z.replace('⦅', '').replace('⦆', '')
        if '[u]' in z or '[r]' in z or '[k]' in z: note = (note + '；' if note else '') + COLOUR_NOTE
        rows.append(dict(card=p, card_en=NAME, card_zh=NAME, part=b['id'], en=en, zh=z, note=note, ref=b['id'], zh_clean=zc, note_full=note))
T = dict(file=NAME, mode='A', card_pos={p: f'第{p}頁' for p in B}, icon_names={}, rows=rows)
json.dump(T, open(W('table.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('rows', len(rows))
