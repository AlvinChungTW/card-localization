# -*- coding: utf-8 -*-
# 譯文的〔名稱〕→ 真正的圖示 {ic_XXXX}（依英文原文中圖示出現的順序對應；連續多個圖示＝一組；併入本段的後續段落也一起算）
# 讀 <工作資料夾>/zh_[a-z].json（翻譯稿，{段落id: 譯文}）→ zh_v2.json
# 名稱和圖示不符時列出（book.json 的 icon_canon：名稱 → unicode；沒寫就用 icon_names 反查），常能抓到誤譯。
import json, glob, re
from book import W, ICON_CANON
B = json.load(open(W('blocks_v2.json'), encoding='utf-8'))
ZH = {}
for f in sorted(glob.glob(W('zh_[a-z].json'))): ZH.update(json.load(open(f, encoding='utf-8')))   # 不要用 zh_*.json：會讀到自己的輸出 zh_v2.json
out = {}; warn = []; n = 0
for bl in B.values():
    for bi, b in enumerate(bl):
        z = ZH.get(b['id'])
        if not z: continue
        en = b['en']; j = bi + 1
        while j < len(bl) and not ZH.get(bl[j]['id']) and not re.fullmatch(r'(\s|\{icon:[^}]*\}|\*)*', bl[j]['en']):
            en += ' ' + bl[j]['en']; j += 1                          # 譯文已併入本段的後續段落
        runs = [re.findall(r'\{icon:(.)\}', r) for r in re.findall(r'(?:\{icon:[^ }]\}\s*)+', en)]
        runs = [['%x' % ord(c) for c in r] for r in runs]
        names = re.findall(r'〔([^〕]*)〕', z)
        if not names: out[b['id']] = z; continue
        if len(names) != len(runs):
            warn.append((b['id'], names, runs)); out[b['id']] = z; continue
        it = iter(runs)
        def rep(m):
            r = next(it); return ''.join('{ic_%s}' % g for g in r)
        z2 = re.sub(r'〔([^〕]*)〕', rep, z)
        for nm, r in zip(names, runs):
            if len(r) == 1 and ICON_CANON.get(nm) and ICON_CANON[nm] != r[0]: warn.append(('名稱與圖示不符', b['id'], nm, r))
        out[b['id']] = z2; n += 1
json.dump(out, open(W('zh_v2.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print('blocks with icons', n); print('warnings', warn)
