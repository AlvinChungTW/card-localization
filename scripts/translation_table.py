"""
translation_table.py — 原文／譯文對照表（只輸出 Excel .xlsx；也能讀回使用者在 Excel 改過的譯文）

1) 匯出：py translation_table.py export table.json <輸出資料夾> <檔名>
   產生 <檔名>_翻譯對照表.xlsx（使用者 2026-12-01 決定只用 Excel，不再產生 .md）

2) 讀回：py translation_table.py import table.json <xlsx 路徑>
   列出使用者改過的列（ref、舊譯文、新譯文），Claude 再把修改套回 content.json（補回 | [b] {圖示} 等標記）後重排。

3) 卡片位置標籤：py translation_table.py labels <patch_jobs.json>
   由每張卡在頁面上的位置算出「第N頁第N張」（每頁從 1 開始，由上到下分排、每排由左到右），輸出 {key: "第1頁第1張"}。
   **不要心算換算內部編號**（內部編號從 0 起、跨頁接著數，很容易數錯）；把結果寫進 table.json 的 card_pos。
   export 時「卡片」欄會顯示 card_pos；特殊用語確認表的「出現位置」也用「<檔名> 第N頁第N張（中文卡名）」。

table.json 格式（Claude 在翻譯時一併產生）：
{
  "file": "事件卡", "mode": "A",                          # A = Claude 翻譯；B = 使用者譯文
  "card_pos": {"7": "第1頁第8張"},                          # labels 指令算出來的位置
  "icon_names": {"7#2": "信用點", "7#0": "負聲望"},          # 對照表裡圖示顯示成〔名稱〕
  "rows": [
    {"card": "7", "card_en": "Night Courier", "card_zh": "夜間信差",
     "part": "主文・台詞", "en": "The courier knows every back alley...",
     "zh": "[i]這名|信差|熟悉|每一條|暗巷…[/i]",                    # content.json 裡的原字串（含標記）
     "note": "", "ref": "7.body[0]"}                        # ref：在 content.json 的位置，讀回時用
  ]
}
"""
import sys, os, re, json
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass


def clean(zh, icon_names):
    """去掉排版標記，給人看的版本：| 刪除、[b][i][h][p] 刪除、{id} → 〔名稱〕"""
    s = zh.replace('|', '')
    s = re.sub(r'\[/?[bihpruk]\]', '', s)   # [p]…[/p]＝膠囊（白色圓角框裡的名稱）；[r][u][k]＝規則書換色，給人看時去掉標記
    s = s.replace('\t', ' …… ').replace('⦅', '').replace('⦆', '')   # 規則書：目錄 tab、不斷開記號（2026-12-24）
    return re.sub(r'\{([\w\-#]+)\}', lambda m: '〔%s〕' % icon_names.get(m.group(1), '圖示'), s)


def style_note(zh):
    notes = []
    if zh.startswith('[i]'): notes.append('斜體')
    b = re.findall(r'\[b\](.*?)\[/b\]', zh)
    if b: notes.append('粗體：' + '、'.join(x.replace('|', '') for x in b))
    if re.search(r'\[h\]', zh): notes.append('小標題')
    return '；'.join(notes)


def pos_labels(jobs):
    """jobs: [{key, page, x, y, w, h}] → {key: '第p頁第n張'}。同一頁內先依 y 分排（中心差 < 半張卡高視為同一排），排內依 x。"""
    out = {}
    pages = {}
    for j in jobs: pages.setdefault(str(j['page']), []).append(j)
    for p, js in pages.items():
        js = sorted(js, key=lambda j: j['y'] + j['h'] / 2)
        rows, cur = [], []
        for j in js:
            cy = j['y'] + j['h'] / 2
            if cur and abs(cy - (cur[0]['y'] + cur[0]['h'] / 2)) > cur[0]['h'] / 2:
                rows.append(cur); cur = []
            cur.append(j)
        if cur: rows.append(cur)
        n = 0
        for r in rows:
            for j in sorted(r, key=lambda j: j['x']):
                n += 1; out[str(j['key'])] = f'第{p}頁第{n}張'
    return out


def export(tj, out_dir, name):
    T = json.load(open(tj, encoding='utf-8')); icons = T.get('icon_names', {})
    rows = T['rows']
    for r in rows:
        r['zh_clean'] = clean(r['zh'], icons)
        r['note_full'] = '；'.join(x for x in (style_note(r['zh']), r.get('note', '')) if x)
    json.dump(T, open(tj, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)   # 存回 zh_clean 供讀回比對
    os.makedirs(out_dir, exist_ok=True)
    mode = '使用者提供譯文（模式 B）' if T.get('mode') == 'B' else 'Claude 翻譯（模式 A）'

    # ---- Excel ----
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    wb = Workbook(); ws = wb.active; ws.title = '翻譯對照表'
    head = ['卡片', '英文卡名', '中文卡名', '位置', '英文原文', '中文譯文（可直接修改）', '備註', 'ref']
    ws.append(head)
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE                 # PDF 裡的控制字元（例：特殊字型的頁碼字形 \x18）Excel 不收，寫入前去掉（2026-12-24）
    def _x(v): return ILLEGAL_CHARACTERS_RE.sub('', v) if isinstance(v, str) else v
    for r in rows:
        ws.append([_x(v) for v in (T.get('card_pos', {}).get(r['card'], r['card']), r.get('card_en', ''), r.get('card_zh', ''), r['part'], r['en'], r['zh_clean'], r['note_full'], r['ref'])])
    widths = [13, 22, 16, 16, 60, 50, 22, 12]
    thin = Side(style='thin', color='BBBBBB')
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = w
    for row in ws.iter_rows():
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical='top')
            c.border = Border(top=thin, bottom=thin, left=thin, right=thin)
            c.font = Font(name='微軟正黑體', size=11)
    for c in ws[1]:
        c.font = Font(name='微軟正黑體', size=11, bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor='4A5A7A')
    for row in ws.iter_rows(min_row=2, min_col=6, max_col=6):
        for c in row: c.fill = PatternFill('solid', fgColor='FFF8DC')      # 可修改欄標淡黃
    ws.freeze_panes = 'E2'
    ws.column_dimensions['H'].hidden = True
    info = wb.create_sheet('說明')
    for line in [f'{name} 翻譯對照表', f'翻譯來源：{mode}', '',
                 '・要修改譯文：直接改「中文譯文」欄（淡黃色），存檔後告訴 Claude。',
                 '・〔 〕內是卡面圖示，請保留在想放的位置；不需要的話可以刪掉並在備註說明。',
                 '・斷行、粗體、斜體由 Claude 排版時處理，不用自己標。',
                 '・請不要修改 ref 欄（已隱藏）。']:
        info.append([line])
    info.column_dimensions['A'].width = 80
    xp = os.path.join(out_dir, f'{name}_翻譯對照表.xlsx')
    wb.save(xp)
    print('wrote', xp)


def import_back(tj, xlsx):
    from openpyxl import load_workbook
    T = json.load(open(tj, encoding='utf-8'))
    old = {r['ref']: r for r in T['rows']}
    ws = load_workbook(xlsx)['翻譯對照表']
    changed = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        ref, new = row[7], (row[5] or '').strip()
        if ref in old and new != old[ref].get('zh_clean', '').strip():
            changed.append(dict(ref=ref, card=row[0], part=row[3], old=old[ref].get('zh_clean'), new=new))
    print(json.dumps(changed, ensure_ascii=False, indent=1))
    print(f'{len(changed)} row(s) changed')


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'export': export(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == 'import': import_back(sys.argv[2], sys.argv[3])
    elif cmd == 'labels': print(json.dumps(pos_labels(json.load(open(sys.argv[2], encoding='utf-8'))), ensure_ascii=False, indent=1))
