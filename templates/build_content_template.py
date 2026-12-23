# -*- coding: utf-8 -*-
"""
翻譯稿範本（卡牌流程第 9 步）：寫出 content.json（排字用）＋ table.json（翻譯對照表用）。複製到工作資料夾後改 CARDS。

usage: py build_content_template.py <工作資料夾> <檔名> [用語表 glossary.json]
寫：<工作資料夾>/zh/content.json、<工作資料夾>/zh/table.json
接著：py scripts/translation_table.py export <工作資料夾>/zh/table.json <檔案資料夾> <檔名>   → <檔名>_翻譯對照表.xlsx

翻譯稿標記（references/typesetting.md）：
  [b]…[/b] 粗體標籤   [i]…[/i] 斜體台詞（整段以 [i] 開頭＝斜體台詞，字小 2px）   [h]…[/h] 內文小標題（34px）
  {圖示名} 句中圖示：先寫名稱，輸出時換成 gen_layout.py 剪下的 {<卡key>#<序號>}（照英文原文中圖示出現的順序）
  | 斷詞點：不用手寫，由 scripts/zh_breaks.py 依詞清單自動加（用語表的譯法、通用詞、這批卡的 EXTRA_WORDS）

用語：先讀用語表，已確認的譯法一律照用；新的特殊用語加進用語表（待確認），見 references/translation.md。
"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'scripts'))      # SKILL 的 scripts/（範本複製出去後，改成 SKILL 的實際路徑）
from zh_breaks import Breaker

WD, FILE = sys.argv[1], sys.argv[2]
GLOSSARY = sys.argv[3] if len(sys.argv) > 3 else None
EXTRA_WORDS = []                       # 這批卡才有、又常被切開的詞（看過換行結果再補）
bk = Breaker(glossary=GLOSSARY, extra_words=EXTRA_WORDS)

ICON_NAMES = {'credit': '信用點'}      # 圖示名 → 對照表上顯示的〔名稱〕

# 每張卡：key 要和 patch_jobs.json／layout.json 一致；type 對應 plan 的版型函式。
# en_* 是英文原文（對照表用，圖示寫成 [credit] 之類），其餘是中文。欄位依版型自訂，plan 程式讀同樣的欄位。
CARDS = [
    dict(key='0', type='body', en_title='Example Card', title='範例卡',
         body=[('[i]Flavour text in italics.[/i]', '[i]斜體的台詞或劇情描述。[/i]'),
               ('Gain [credit]2,000.', '獲得{credit}2,000。')],
         tag=('Crew', '船員')),
]


def icons_to_ids(key, s, counter):
    """{名稱} → {key#n}（n＝這張卡第幾個句中圖示，順序要和 gen_layout.py 的 icons 一致）"""
    def rep(m):
        n = counter[0]; counter[0] += 1
        return '{%s#%d}' % (key, n)
    return re.sub(r'\{(\w+)\}', rep, s)


content, rows, icon_names = {}, [], {}
for c in CARDS:
    k = c['key']; cnt = [0]; out = dict(title=c['title'])

    def zh(s, part, en):
        s2 = icons_to_ids(k, s, cnt)
        b = bk.brk(s2); Breaker.check(s2, b)
        rows.append(dict(card=k, card_en=c['en_title'], card_zh=c['title'], part=part, en=en, zh=b, note='', ref=f'{k}.{part}'))
        return b

    rows.append(dict(card=k, card_en=c['en_title'], card_zh=c['title'], part='卡名', en=c['en_title'], zh=c['title'], note='', ref=f'{k}.title'))
    names = [m.group(1) for en, z in c.get('body', []) for m in re.finditer(r'\{(\w+)\}', z)]
    out['body'] = [zh(z, f'body[{i}]', en) for i, (en, z) in enumerate(c.get('body', []))]
    for i, nm in enumerate(names):
        icon_names[f'{k}#{i}'] = ICON_NAMES.get(nm, nm)
    if c.get('tag'):
        out['tag'] = c['tag'][1]
        rows.append(dict(card=k, card_en=c['en_title'], card_zh=c['title'], part='標籤', en=c['tag'][0], zh=c['tag'][1], note='', ref=f'{k}.tag'))
    content[k] = out

os.makedirs(os.path.join(WD, 'zh'), exist_ok=True)
json.dump(content, open(os.path.join(WD, 'zh', 'content.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
card_pos = {}                                                        # 用 translation_table.py labels <patch_jobs.json> 算出的「第N頁第N張」
cp = os.path.join(WD, 'card_pos.json')
if os.path.exists(cp): card_pos = json.load(open(cp, encoding='utf-8'))
json.dump(dict(file=FILE, mode='A', card_pos=card_pos, icon_names=icon_names, rows=rows),
          open(os.path.join(WD, 'zh', 'table.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('cards', len(content), 'rows', len(rows))
for r in rows: print(' ', r['ref'], r['zh'])
