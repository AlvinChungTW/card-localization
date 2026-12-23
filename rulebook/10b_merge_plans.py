# -*- coding: utf-8 -*-
# 10_plan.py 分組平行跑（py 10_plan.py 1 2 3 4 …）後，把各組的 plan_v2_<頁碼>.json、plan_v2_meta_<頁碼>.json 合併成
# plan_v2.json、plan_v2_meta.json（11_preview.py 與 GIMP 端 render_plan 讀合併後的檔）。
# usage: py 10b_merge_plans.py
import json, glob, os, re
from book import W
plan, meta = {}, dict(kpage={}, icons={})
parts = sorted(f for f in glob.glob(W('plan_v2_*.json')) if re.search(r'plan_v2_[\d_]+\.json$', f))
for f in parts:
    p = json.load(open(f, encoding='utf-8'))
    dup = set(p) & set(plan)
    if dup: raise SystemExit('段落重複出現在兩組：%s（%s）' % (sorted(dup)[:5], os.path.basename(f)))
    plan.update(p)
    mf = f.replace('plan_v2_', 'plan_v2_meta_')
    if os.path.exists(mf):
        m = json.load(open(mf, encoding='utf-8')); meta['kpage'].update(m.get('kpage', {})); meta['icons'].update(m.get('icons', {}))
if not parts: raise SystemExit('沒有 plan_v2_<頁碼>.json 可合併')
json.dump(plan, open(W('plan_v2.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
json.dump(meta, open(W('plan_v2_meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print('merged', len(parts), 'parts →', len(plan), 'blocks, pages', sorted({v['page'] for v in plan.values()}))
