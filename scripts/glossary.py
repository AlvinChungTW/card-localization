"""
glossary.py — 特殊用語翻譯確認表（跨檔案共用的用語表：人名、地名、陣營、遊戲術語、圖示名稱…）

同一批（同一款遊戲）的所有檔案共用一份 glossary.json，存在 <專案根目錄>/<桌遊名稱>/用語表/<桌遊名稱>_glossary.json。
已確認的用語之後每個檔案都必須照用；新檔案出現新用語時加進來（status=待確認），再請使用者確認。

1) 匯出確認表：py glossary.py export <glossary.json> <輸出資料夾> <桌遊名稱>
   產生 <桌遊名稱>_特殊用語翻譯確認表.xlsx（只用 Excel）。待確認的排前面；Excel 末尾留空白列讓使用者自行新增用語。

2) 讀回使用者改過的表：py glossary.py import <glossary.json> <xlsx> [--confirm-rest]
   列出改過的譯法、使用者新增的用語，更新 glossary.json。**翻譯確認完全照使用者在「翻譯確認」欄選的**（已確認／待確認／保留待確認／沿用原文）；
   使用者可能只核對了一部分，所以不會自動把待確認改成已確認。
   使用者明確說「其他都 OK」時才加 --confirm-rest：把仍是「待確認」的列改成已確認（「保留待確認」不動）。
   **已確認、沿用原文的列，Claude 不能自行修改譯法**；只有使用者能改。

3) 套用到某檔案的翻譯稿：py glossary.py apply <glossary.json> <content.json> <table.json> <檔名> [--write]
   - 已套用過舊譯法（applied[檔名]）且譯法被改了的用語：在 content.json 所有字串裡把舊譯法換成新譯法
     （舊譯法中間夾著 | 斷詞點也找得到），列出每一處修改；--write 才真的寫回。
   - 使用者新增、或還沒套用到這個檔案的用語：列出英文原文含該用語的列，由 Claude 手動改寫句子。
   改完 Claude 要逐句看過通順與否，再重新匯出翻譯對照表給使用者做最後確認。

4) 列出待確認：py glossary.py pending <glossary.json>

5) 一致性檢查：py glossary.py check <glossary.json> <table.json>
   英文原文含已確認用語的每一列，中文裡應有該用語的確認譯法；列出缺少的列逐一檢查（每筆用語可加 "match" 正規式指定英文比對方式）。

6) 沿用原文：確認表的「翻譯確認」欄（舊名「狀態」）選項為 待確認／已確認／保留待確認／沿用原文。
   開工時不另外詢問人名、地名要不要翻。選「沿用原文」→ status = 沿用原文、確認譯法就是英文原文（zh == en），
   也算確認完成。單獨一塊的名稱（卡名欄等）去英文時原樣保留，句子裡的名稱用英文寫進中文句。
   import 會列出 en_zh_switch（原文↔中文切換），底圖要跟著補清除或貼回原字。

glossary.json 格式：
{
  "series": "<桌遊名稱>",
  "terms": [
    {"id": "T001", "cat": "人名", "en": "Ada Lin", "zh": "艾達‧林", "suggested": "艾達‧林",
     "status": "待確認",                                     # 待確認／已確認／保留待確認／沿用原文
     "source": "claude", "where": ["角色卡_正面 第2頁第6張（艾達‧林）"], "note": "",
     "applied": {"角色卡_正面": "艾達‧林"}}                  # 各檔案 content.json 目前用的譯法
  ]
}
類別：人名、地名、船艦、道具、裝備、物品、陣營、遊戲術語、關鍵字、圖示、卡片類型、其他。
"""
import sys, os, re, json
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

CATS = ['人名', '地名', '船艦', '道具', '裝備', '物品', '陣營', '遊戲術語', '關鍵字', '圖示', '卡片類型', '其他']
KEEP_ORIG = '沿用原文'
KEEP = '保留待確認'


def load(p):
    return json.load(open(p, encoding='utf-8'))


def save(G, p):
    json.dump(G, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def next_id(G):
    n = max([int(t['id'][1:]) for t in G['terms'] if re.fullmatch(r'T\d+', t.get('id', ''))] or [0])
    return 'T%03d' % (n + 1)


def ordered(G):
    rank = {'待確認': 0, KEEP: 0, '已確認': 1, KEEP_ORIG: 1}
    return sorted(G['terms'], key=lambda t: (rank.get(t.get('status'), 0), CATS.index(t['cat']) if t.get('cat') in CATS else 99, t['id']))


HEAD = ['編號', '類別', '英文用語', 'Claude 建議譯法', '確認譯法（可修改）', '翻譯確認', '出現位置', '備註（可填寫）']
STATES = ['待確認', '已確認', KEEP, KEEP_ORIG]          # 「翻譯確認」欄的選項
DONE = ('已確認', KEEP_ORIG)                              # 這兩種都算確認完成


def is_done(t):
    return t.get('status') in DONE


def export(gp, out_dir, name):
    G = load(gp); terms = ordered(G)
    os.makedirs(out_dir, exist_ok=True)
    pend = [t for t in terms if not is_done(t)]
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.utils import get_column_letter as L
    wb = Workbook(); ws = wb.active; ws.title = '特殊用語'
    ws.append(HEAD)
    for t in terms:
        ws.append([t['id'], t.get('cat', ''), t['en'], t.get('suggested', t['zh']), t['zh'],
                   t.get('status', '待確認'), '、'.join(t.get('where', [])), t.get('note', '')])
    n_data = len(terms)
    BLANK = 30
    for _ in range(BLANK):
        ws.append([''] * len(HEAD))
    widths = [8, 11, 28, 22, 24, 13, 34, 30]
    thin = Side(style='thin', color='BBBBBB')
    yellow = PatternFill('solid', fgColor='FFF8DC'); grey = PatternFill('solid', fgColor='F2F2F2')
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = w
    for r_i, row in enumerate(ws.iter_rows(), 1):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical='top')
            c.border = Border(top=thin, bottom=thin, left=thin, right=thin)
            c.font = Font(name='微軟正黑體', size=11)
        if r_i == 1: continue
        is_blank = r_i > n_data + 1
        done = not is_blank and row[5].value in DONE
        for c in row:
            if done: c.font = Font(name='微軟正黑體', size=11, color='7F7F7F')
        editable = (1, 2, 4, 5, 7) if is_blank else (4, 5, 7)          # 0-based：類別/英文/確認譯法/翻譯確認/備註
        for k in editable:
            row[k].fill = yellow
        if is_blank:
            row[0].fill = grey
    for c in ws[1]:
        c.font = Font(name='微軟正黑體', size=11, bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor='4A5A7A')
    last = n_data + BLANK + 1
    dv = DataValidation(type='list', formula1='"' + ','.join(CATS) + '"', allow_blank=True)
    dv2 = DataValidation(type='list', formula1='"' + ','.join(STATES) + '"', allow_blank=True)
    for d in (dv, dv2): ws.add_data_validation(d)
    dv.add(f'B2:B{last}'); dv2.add(f'F2:F{last}')
    ws.freeze_panes = 'D2'
    info = wb.create_sheet('說明')
    for line in [f'{name} 特殊用語翻譯確認表', '',
                 '・這張表是同一款桌遊所有檔案共用的用語表，確認後每個檔案都照這裡的譯法翻譯。',
                 '・人名、地名、船艦、道具、裝備、物品等各種名詞都列在這裡。',
                 '・「翻譯確認」欄的選項：',
                 '    已確認＝照「確認譯法」欄的中文翻譯。Claude 不會自行修改。',
                 f'    {KEEP_ORIG}＝不翻譯，保留英文原文（卡名欄等單獨的名稱，去英文時原樣保留；句子裡的名稱用英文寫進中文句）。',
                 '    待確認＝還沒看。',
                 f'    {KEEP}＝看過但還沒決定。',
                 '・要改譯法：直接改「確認譯法」欄（淡黃色）。',
                 f'・要新增用語：在表格下方的空白列填「英文用語」和「確認譯法」（不翻譯的話，翻譯確認選「{KEEP_ORIG}」），類別可用下拉選單。',
                 '・可以分次核對。全部看完、其餘都沒問題時，直接告訴 Claude「其他都 OK」。',
                 '・灰字是之前已確認過的用語，一樣可以修改。',
                 '・改完存檔後告訴 Claude；Claude 會把新譯法套進翻譯對照表，再給你做最後確認。',
                 '・「編號」欄請不要修改。']:
        info.append([line])
    info.column_dimensions['A'].width = 100
    xp = os.path.join(out_dir, f'{name}_特殊用語翻譯確認表.xlsx')
    wb.save(xp)
    print('wrote', xp); print(f'{len(terms)} terms, {len(pend)} pending')


def import_back(gp, xlsx, confirm_rest=False):
    """依表頭名稱讀欄位（相容舊版：「狀態」欄、「處理方式」欄）。"""
    from openpyxl import load_workbook
    G = load(gp); by_id = {t['id']: t for t in G['terms']}
    ws = load_workbook(xlsx)['特殊用語']
    rows = list(ws.iter_rows(values_only=True))
    hdr = [str(h or '') for h in rows[0]]

    def col(*prefixes):
        for p in prefixes:
            for i, h in enumerate(hdr):
                if h.startswith(p): return i
        return None
    ci = dict(id=col('編號'), cat=col('類別'), en=col('英文'), zh=col('確認譯法'),
              st=col('翻譯確認', '狀態'), method=col('處理方式'), note=col('備註'))

    def get(r, k):
        i = ci[k]
        return str(r[i]).strip() if i is not None and i < len(r) and r[i] is not None else ''
    changed, added, kept, switch = [], [], [], []
    for r in rows[1:]:
        tid, cat, en, zh, st, method, note = (get(r, k) for k in ('id', 'cat', 'en', 'zh', 'st', 'method', 'note'))
        if method == KEEP_ORIG: st = KEEP_ORIG                         # 舊版「處理方式」欄
        if tid and tid in by_id:
            t = by_id[tid]
            if st == KEEP_ORIG and (not zh or re.search(r'[\u3400-\u9fff]', zh)):
                zh = t['en']                                           # 沿用原文 → 譯法就是英文原文；使用者改過的英文寫法（如 the Maw→Maw）照用
            if zh and zh != t['zh']:
                changed.append(dict(id=tid, en=t['en'], old=t['zh'], new=zh))
                was_en, now_en = t['zh'] == t['en'], zh == t['en']
                if was_en != now_en:     # 去英文要跟著改：原文→中文 補清除；中文→原文 貼回原字
                    switch.append(dict(id=tid, en=t['en'], to='中文（補做去英文）' if was_en else f'{KEEP_ORIG}（從轉正圖貼回原字）',
                                       where=t.get('where', [])))
                t['zh'] = zh
            if note != (t.get('note') or ''): t['note'] = note
            if cat and cat != t.get('cat'): t['cat'] = cat
            if st in STATES:
                t['status'] = st
            if confirm_rest and t['status'] == '待確認':
                t['status'] = '已確認'
            if t['status'] == KEEP: kept.append(tid)
        elif en and (zh or st == KEEP_ORIG):
            if st == KEEP_ORIG: zh = en
            t = dict(id=next_id(G), cat=cat or '其他', en=en, zh=zh, suggested='', note=note, where=[],
                     status=st if st in STATES else '已確認', source='user', applied={})
            G['terms'].append(t); by_id[t['id']] = t; added.append(dict(id=t['id'], en=en, zh=zh, status=t['status']))
    for t in G['terms']: t.pop('method', None)                      # 舊欄位，不再使用
    save(G, gp)
    from collections import Counter
    cnt = Counter(t.get('status') for t in G['terms'])
    print(json.dumps(dict(changed=changed, added=added, keep_pending=kept, en_zh_switch=switch), ensure_ascii=False, indent=1))
    print(f'{len(changed)} changed, {len(added)} added, {len(switch)} 原文/中文 switch(es) | 翻譯確認:', dict(cnt))
    if switch: print('注意：en_zh_switch 的名稱若是單獨一塊（卡名欄等），底圖要補做去英文或從轉正圖貼回原字（removal-methods.md「保留原文的名詞」）。')


def walk(o, path=''):
    if isinstance(o, str):
        yield path, o
    elif isinstance(o, dict):
        for k, v in o.items(): yield from walk(v, f'{path}.{k}' if path else k)
    elif isinstance(o, list):
        for i, v in enumerate(o): yield from walk(v, f'{path}[{i}]')


def set_path(o, path, val):
    toks = re.findall(r'[^.\[\]]+|\[\d+\]', path)
    for t in toks[:-1]:
        o = o[int(t[1:-1])] if t.startswith('[') else o[t]
    t = toks[-1]
    if t.startswith('['): o[int(t[1:-1])] = val
    else: o[t] = val


def apply(gp, cp, tp, fname, write):
    """所有「舊譯法→新譯法」**一次同時替換**（單一正規式、長的優先），避免連鎖誤換：
    例：fame 名聲→聲望、reputation 聲望→關係；逐一替換會把「名聲」變成「關係」。"""
    G = load(gp); C = load(cp); T = load(tp) if tp and os.path.exists(tp) else {'rows': []}
    pairs, manual = {}, []
    for t in G['terms']:
        if t.get('status') == KEEP: continue
        old = (t.get('applied') or {}).get(fname)
        if old and old != t['zh']:
            pairs[old] = (t['id'], t['zh'])
        elif not old:
            hit = [r for r in T['rows'] if re.search(r'\b' + re.escape(t['en']) + r'\b', r.get('en', ''), re.I)]
            if hit:
                manual.append(dict(term=t['id'], en=t['en'], zh=t['zh'], rows=[(r['ref'], r['en']) for r in hit]))
    edits = []
    if pairs:
        olds = sorted(pairs, key=len, reverse=True)
        pat = re.compile('|'.join('(' + r'\|?'.join(re.escape(ch) for ch in o) + ')' for o in olds))
        def sub(m):
            o = olds[m.lastindex - 1]; return pairs[o][1]
        for path, s in list(walk(C)):
            ns = pat.sub(sub, s)
            if ns != s:
                edits.append(dict(ref=path, old=s, new=ns)); set_path(C, path, ns)
        if write:
            for o, (tid, zh) in pairs.items():
                next(t for t in G['terms'] if t['id'] == tid)['applied'][fname] = zh
    if write:
        json.dump(C, open(cp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); save(G, gp)
    print(json.dumps(dict(replace=[f'{o}→{z}' for o, (_, z) in pairs.items()], auto_edits=edits, needs_manual=manual), ensure_ascii=False, indent=1))
    print(f'{len(edits)} string(s) auto-replaced' + ('' if write else ' (dry run; add --write)') + f', {len(manual)} term(s) need manual rewrite')
    print('提醒：自動替換後要逐句檢查通順（語序、量詞）；manual 的用語改完後，把 applied[檔名] 設成新譯法。')


def check(gp, tp, fname):
    """一致性檢查：英文原文含某用語的每一列，中文譯文裡應該要有該用語的確認譯法。列出缺少的，由 Claude 逐一判斷。"""
    G = load(gp); T = load(tp); miss = []
    for t in G['terms']:
        if t.get('cat') == '圖示' or t.get('status') not in ('已確認', KEEP_ORIG): continue
        rx = t.get('match') or (r'\b' + re.escape(t['en']) + r'\b')
        zh_plain = lambda z: re.sub(r'\[/?[bih]\]|\|', '', z)
        for r in T['rows']:
            if re.search(rx, r.get('en', ''), re.I) and t['zh'] not in zh_plain(r.get('zh', '')):
                miss.append(f"{t['id']} {t['en']}→{t['zh']} | {T.get('card_pos', {}).get(r['card'], r['card'])} {r['part']} | {zh_plain(r['zh'])}")
    print('\n'.join(miss)); print(f'{len(miss)} row(s) where a confirmed term is not found (check each: may be fine, e.g. different word form)')


def pending(gp):
    G = load(gp)
    p = [t for t in G['terms'] if t.get('status') not in ('已確認', KEEP_ORIG)]
    for t in p: print(t['id'], t.get('cat'), t['en'], '→', t['zh'], '|', '、'.join(t.get('where', [])[:4]))
    print(f'{len(p)} pending of {len(G["terms"])}')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'export': export(a[1], a[2], a[3])
    elif a[0] == 'import': import_back(a[1], a[2], '--confirm-rest' in a)
    elif a[0] == 'apply': apply(a[1], a[2], a[3], a[4], '--write' in a)
    elif a[0] == 'pending': pending(a[1])
    elif a[0] == 'check': check(a[1], a[2], a[3] if len(a) > 3 else '')
