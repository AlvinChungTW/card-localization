# -*- coding: utf-8 -*-
"""
安裝後的自我檢查（不需要 GIMP）：用程式產生假的卡牌掃描頁、假的規則書 PDF，把本機端工具實際跑一遍。
usage: py tests/smoke_test.py [暫存資料夾]      （Windows 用 py；macOS／Linux 用 python3）
全部通過會印出「ALL OK」。任何一步失敗會印出是哪一步、錯誤訊息，方便排除（多半是套件或字型沒裝好）。
"""
import os, sys, json, shutil, subprocess, tempfile, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCR = os.path.join(SKILL, 'scripts'); RB = os.path.join(SKILL, 'rulebook'); TPL = os.path.join(SKILL, 'templates')
sys.path.insert(0, SCR)
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
WD = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), 'card_loc_smoke_測試')   # 刻意用中文路徑
results = []


def run(*args, cwd=None, env=None):
    e = dict(os.environ, PYTHONIOENCODING='utf-8'); e.update(env or {})
    r = subprocess.run([sys.executable] + list(args), cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace', env=e)
    if r.returncode != 0:
        raise RuntimeError('%s 失敗：\n%s' % (os.path.basename(args[0]), (r.stdout + r.stderr)[-1500:]))
    return r.stdout


def step(name):
    def deco(fn):
        try:
            fn(); results.append((name, True, '')); print('  OK  ', name)
        except Exception as ex:
            results.append((name, False, str(ex))); print('  FAIL', name, '\n', str(ex)[:1500]); traceback.print_exc(limit=1)
        return fn
    return deco


print('SKILL:', SKILL); print('工作資料夾:', WD)
shutil.rmtree(WD, ignore_errors=True); os.makedirs(WD)


@step('Python 套件（numpy、opencv、Pillow、openpyxl、pypdf、PyMuPDF、fontTools）')
def _():
    import numpy, cv2, PIL, openpyxl, pypdf, pymupdf, fontTools  # noqa


@step('字型 Noto Sans TC（可變字型，Regular／Bold／Black）')
def _():
    from zh_engine import find_cjk_font, load_font
    p = find_cjk_font(); print('       ', p)
    for w in ('Regular', 'Bold', 'Black'):
        assert load_font(w, 32).getlength('中文字') > 60


# ---------------------------------------------------------------- 卡牌流程（本機端）
import numpy as np, cv2
from imgio import imread, imwrite


@step('產生假的掃描頁（2 張歪 0.8° 的卡，有英文字）')
def _():
    os.makedirs(os.path.join(WD, 'pages_orig'))
    page = np.full((3508, 2480, 3), 250, np.uint8)
    for i, (cx, cy) in enumerate([(700, 900), (1750, 900)]):
        card = np.full((1060, 680, 3), (205, 215, 225), np.uint8)
        cv2.rectangle(card, (25, 100), (655, 600), (240, 240, 235), -1)
        for k in range(5):
            cv2.putText(card, 'Deliver this cargo now %d' % k, (60, 160 + 60 * k), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (40, 40, 40), 2)
        M = cv2.getRotationMatrix2D((340, 530), 0.8, 1.0)
        rc = cv2.warpAffine(card, M, (680, 1060), borderValue=(250, 250, 250))
        page[cy - 530:cy + 530, cx - 340:cx + 340] = rc
    assert imwrite(os.path.join(WD, 'pages_orig', 'page_1.png'), page)


@step('find_cards2.py：找卡、量角度')
def _():
    run(os.path.join(SCR, 'find_cards2.py'), os.path.join(WD, 'pages_orig'), os.path.join(WD, 'angles.json'))
    A = json.load(open(os.path.join(WD, 'angles.json')))
    assert len(A) == 2, A
    assert all(0.5 < abs(a['angle']) < 1.1 for a in A), [a['angle'] for a in A]


@step('gen_mask.py：ink 區域去英文（inpaint）')
def _():
    A = sorted(json.load(open(os.path.join(WD, 'angles.json'))), key=lambda a: a['bbox'][0])
    x, y, w, h = A[0]['bbox']
    json.dump([{'kind': 'ink', 'x0': 30, 'y0': 105, 'x1': 650, 'y1': 595}], open(os.path.join(WD, 'zones.json'), 'w'))
    run(os.path.join(SCR, 'gen_mask.py'), os.path.join(WD, 'pages_orig', 'page_1.png'), str(x), str(y), str(w), str(h),
        os.path.join(WD, 'zones.json'), os.path.join(WD, 'c0'))
    out = imread(os.path.join(WD, 'c0_inp.png')); assert out is not None and out.shape[0] == h


@step('zh_breaks.py：自動斷詞點')
def _():
    from zh_breaks import Breaker
    bk = Breaker(extra_words=['巡邏隊'])
    s = '如果你與所在格中的巡邏隊是{X}關係，結束你的行動步驟。'
    b = bk.brk(s); Breaker.check(s, b)
    assert '巡邏隊' in b.split('|') and '{X}關係，' in b.split('|'), b


@step('zh_engine.py＋readability.py：排字與對比檢查')
def _():
    from zh_engine import Engine
    from readability import contrast_pass, ratio
    ST = dict(rule=dict(weight='Regular', size=32, color='#1c1c24'), label=dict(weight='Bold', size=32, color='#0e0f18'),
              head=dict(weight='Bold', size=34, color='#1a1b28'), quote_color='#2e2e36', name=dict(weight='Black', size=38, color='#666666'))
    eng = Engine(styles=ST)
    items, size = eng.layout_block(['[i]斜體|台詞。[/i]', '運送|此貨物。|然後|結束|你的|回合。'], 340, 300, 100, 400, 250, 'centre')
    assert len(items) >= 2 and 24 <= size <= 32
    plan = {'c0': dict(page=1, items=items + [eng.single_line('卡名', 'name', 340, 60, 500)])}
    rep = contrast_pass(plan, lambda *a: np.array([120, 120, 120]), lambda w, s: eng.font(w, s), lambda s: 30)
    cols = {s['color'] for it in plan['c0']['items'] for s in it['segs'] if s['type'] == 'text'}
    assert cols == {'#000000'} and min(r[4] for r in rep) > 4.7, (cols, rep)   # 中灰底到不了 7:1：照原方向停在純黑，不翻成白字


@step('translation_table.py：匯出／讀回翻譯對照表（Excel）')
def _():
    T = dict(file='測試檔', mode='A', card_pos={'0': '第1頁第1張'}, icon_names={'0#0': '信用點'},
             rows=[dict(card='0', card_en='Test', card_zh='測試', part='主文', en='Gain [credit]2.', zh='獲得|{0#0}2。', note='', ref='0.body[0]')])
    tj = os.path.join(WD, 'table.json'); json.dump(T, open(tj, 'w', encoding='utf-8'), ensure_ascii=False)
    run(os.path.join(SCR, 'translation_table.py'), 'export', tj, WD, '測試檔')
    x = os.path.join(WD, '測試檔_翻譯對照表.xlsx'); assert os.path.exists(x)
    run(os.path.join(SCR, 'translation_table.py'), 'import', tj, x)


@step('glossary.py：特殊用語翻譯確認表 匯出／讀回')
def _():
    G = dict(series='測試桌遊', terms=[dict(id='T001', cat='遊戲術語', en='cargo', zh='貨物', suggested='貨物', status='待確認', source='claude',
                                         where=['測試檔 第1頁第1張（測試）'], applied={'測試檔': '貨物'}, note='')])
    gj = os.path.join(WD, 'glossary.json'); json.dump(G, open(gj, 'w', encoding='utf-8'), ensure_ascii=False)
    run(os.path.join(SCR, 'glossary.py'), 'export', gj, WD, '測試桌遊')
    xs = [f for f in os.listdir(WD) if f.endswith('確認表.xlsx')]; assert xs, os.listdir(WD)
    run(os.path.join(SCR, 'glossary.py'), 'import', gj, os.path.join(WD, xs[0]))


@step('templates/build_content_template.py：翻譯稿範本')
def _():
    run(os.path.join(TPL, 'build_content_template.py'), os.path.join(WD, 'tpl'), '範例')
    assert os.path.exists(os.path.join(WD, 'tpl', 'zh', 'content.json'))


@step('merge_pdf.py：合成 PDF（緊密排列頁＋layout.json）')
def _():
    d = os.path.join(WD, 'pack'); os.makedirs(d)
    pg = np.full((3508, 2480, 3), 255, np.uint8); cells = []
    for i in range(2):
        pg[100:1150, 100 + i * 670:100 + (i + 1) * 670] = (60 + 80 * i, 120, 180)
        cells.append(dict(key=str(i), src_page=1, sx=0, sy=0, dst_page=1, tx=100 + i * 670, ty=100))
    from PIL import Image
    Image.fromarray(pg[:, :, ::-1]).save(os.path.join(d, '測試_中文_v1_緊密排列_p1.png'), dpi=(300, 300))
    json.dump(dict(cell=[670, 1050], cols=3, rows=3, per_page=9, pages=1, origin=[100, 100], margin_px=59, cards=cells),
              open(os.path.join(d, '測試_中文_v1_緊密排列_layout.json'), 'w'))
    out = run(os.path.join(SCR, 'merge_pdf.py'), 'cards', d, '測試_卡牌',
              os.path.join(d, '測試_中文_v1_緊密排列') + '|' + os.path.join(d, '測試_中文_v1_緊密排列_layout.json'))
    assert any(f.endswith('.pdf') for f in os.listdir(d)), out
    land = os.path.join(d, '橫式_中文_v1_緊密排列'); q = np.full((3508, 2480, 3), 255, np.uint8); q[100:770, 100:1150] = (90, 160, 40); q[100:130, 100:1150] = 0   # 橫式卡，上緣黑邊
    Image.fromarray(q).save(land + '_p1.png', dpi=(300, 300))
    json.dump(dict(cell=[1050, 670], cols=2, rows=4, per_page=8, pages=1, origin=[100, 100], margin_px=59, cards=[dict(key='L', src_page=1, sx=0, sy=0, dst_page=1, tx=100, ty=100)]), open(land + '_layout.json', 'w'))
    kp = os.path.join(d, 'kp'); os.makedirs(kp)
    out = run(os.path.join(SCR, 'merge_pdf.py'), 'cards', d, '混排', '--mixed', '--rotate', 'no', '--keep-png', kp, os.path.join(d, '測試_中文_v1_緊密排列') + '|' + os.path.join(d, '測試_中文_v1_緊密排列_layout.json'), land + '|' + land + '_layout.json')
    assert '3 張卡，1 頁；逐張比對不同：0' in out and '組 2' not in out, out
    m = np.asarray(Image.open(os.path.join(kp, '混排_p1.png')).convert('RGB')); x0, y0 = (2480 - 3 * 670) // 2 + 2 * 670, (3508 - 3 * 1050) // 2
    assert (m[y0 + 500, x0 + 655] == 0).all() and tuple(m[y0 + 500, x0 + 100]) == (90, 160, 40)          # 順時針轉：原上緣朝右


# ---------------------------------------------------------------- 色條去英文、驗收檢查（2026-12-16 加入）
def _bar(w=600, h=80, dark=False, seed=1):
    """假色條：水平漸層＋中間一塊反光＋細橫紋＋雜訊（深色條：接近黑）"""
    rng = np.random.default_rng(seed)
    xx = np.linspace(0, 1, w)[None, :]; yy = np.arange(h)[:, None]
    if dark:
        base = 8 + 4 * xx + 0 * yy
    else:
        base = 150 + 40 * xx + 70 * np.exp(-((np.arange(w)[None, :] - w * 0.4) ** 2) / (2 * 90 ** 2)) + 0 * yy
    base = base + 3 * np.sin(yy * 2.1) + rng.normal(0, 1.5, (h, w))
    img = np.stack([base * 0.8, base * 0.95, base], -1)
    return np.clip(img, 0, 255).astype(np.uint8)


@step('strip_fill.py：色條只補字母，保留反光（深字淺底、亮字深底）')
def _():
    from strip_fill import strip_fill, letter_centre
    for dark in (False, True):
        clean = _bar(dark=dark); txt = clean.copy()
        cv2.putText(txt, 'Hijacking Gargo', (150, 55), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (240, 240, 240) if dark else (30, 30, 30), 3, cv2.LINE_AA)
        out, M, info = strip_fill(txt, (0, 0, 600, 80), 'light' if dark else 'dark')
        assert info['n'] >= 5, info
        assert (out[~M] == txt[~M]).all(), '遮罩外的像素被改了'
        d = np.abs(out.astype(int) - clean.astype(int)).max(2)
        assert d[M].mean() < 8, ('補的地方和乾淨色條差太多', d[M].mean())
        assert ((np.abs(txt.astype(int) - clean.astype(int)).max(2) > 40) & ~M).sum() < 15, '有字母沒被收進遮罩'
        cx, cy = letter_centre(txt, out, (0, 0, 600, 80))
        assert abs(cy - 45) < 8 and 250 < cx < 295, (cx, cy)           # 字從 x=150 開始、寬約 245


@step('paper_lumfix.py＋removal_check.py：抓得到範圍外改動、淡斑；修正後淡斑變小')
def _():
    from removal_check import check
    from paper_lumfix import lumfix
    rng = np.random.default_rng(3)
    clean = np.clip(np.full((300, 500, 3), 225.0) + 4 * np.sin(np.arange(300)[:, None, None] * 2.1) + rng.normal(0, 1.5, (300, 500, 3)), 0, 255).astype(np.uint8)
    orig = clean.copy()
    for k in range(3):
        cv2.putText(orig, 'Test the cargo %d' % k, (40, 90 + 60 * k), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (40, 40, 40), 2)
    rem = clean.copy()
    rem[130:160, 200:300] = 236                                         # 平而偏亮的小方塊（boxfill 常見）
    rem[280:290, 470:490] = 0                                           # 範圍外被改到
    zones = [{'kind': 'paper', 'x0': 20, 'y0': 40, 'x1': 480, 'y1': 240}]
    rep = check(orig, rem, zones)
    assert rep['outside']['px'] > 0, rep['outside']
    assert any(b['max_dev'] >= 5 for b in rep['blotch']), rep['blotch']
    Z = np.zeros(orig.shape[:2], bool); Z[40:240, 20:480] = True
    fixed, corr = lumfix(orig, rem, Z)
    before = abs(rem[130:160, 200:300].astype(int).mean() - clean[130:160, 200:300].astype(int).mean())
    after = abs(fixed[130:160, 200:300].astype(int).mean() - clean[130:160, 200:300].astype(int).mean())
    assert after < before * 0.6, (before, after)
    assert (fixed[~Z] == rem[~Z]).all(), 'lumfix 改到紙面範圍外'
    from paper_lumfix import revert_nontext
    bad = clean.copy(); bad[200:215, 400:420] = 90                       # 沒有字的地方被補壞（例：圓角被貼黑塊）
    rv, n = revert_nontext(orig, bad, Z)
    assert (rv[200:215, 400:420] == orig[200:215, 400:420]).all() and n >= 300, n


@step('card_bounds.py：卡片內有近白亮帶也量得到整張')
def _():
    from card_bounds import card_bounds
    img = np.full((1120, 760, 3), 255, np.uint8)
    img[30:1085, 40:720] = (190, 200, 170)
    img[900:920, 40:720] = 250                                          # 卡內接近白色的亮帶（20 列）
    x, y, w, h = card_bounds(img)
    assert (x, y, w, h) == (40, 30, 680, 1055), (x, y, w, h)


@step('gen_mask.py：grad／white 區域改用 strip_fill')
def _():
    pg = np.full((400, 700, 3), 250, np.uint8)
    bar = _bar(); pg[100:180, 50:650] = bar
    cv2.putText(pg, 'Rebel Prison Break', (180, 155), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (30, 30, 30), 3, cv2.LINE_AA)
    dbar = _bar(dark=True); pg[250:330, 50:650] = dbar
    cv2.putText(pg, 'Grand Admiral', (200, 305), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (240, 240, 240), 3, cv2.LINE_AA)
    p = os.path.join(WD, 'bars.png'); imwrite(p, pg)
    json.dump([{'kind': 'grad', 'x0': 0, 'y0': 0, 'x1': 600, 'y1': 80}, {'kind': 'white', 'x0': 0, 'y0': 150, 'x1': 600, 'y1': 230}],
              open(os.path.join(WD, 'bars_z.json'), 'w'))
    run(os.path.join(SCR, 'gen_mask.py'), p, '50', '100', '600', '230', os.path.join(WD, 'bars_z.json'), os.path.join(WD, 'bars'))
    out = imread(os.path.join(WD, 'bars_inp.png'))
    d1 = np.abs(out[0:80].astype(int) - bar.astype(int)).max(2); d2 = np.abs(out[150:230].astype(int) - dbar.astype(int)).max(2)
    assert d1.mean() < 3 and d2.mean() < 3 and (d1 > 60).sum() < 15 and (d2 > 60).sum() < 15, (d1.mean(), d2.mean(), (d1 > 60).sum(), (d2 > 60).sum())


@step('批次清單結案 close／reopen（完成_ 前綴、製作筆記路徑替換）（2026-12-23 加入）')
def _():
    root = os.path.join(WD, 'proj', 'GIMP-MCP'); g = 'Game X'; B = os.path.join(SCR, 'batch.py')
    os.makedirs(os.path.join(root, g, '完成', '卡A')); os.makedirs(os.path.join(root, g, '製作筆記'))
    note = os.path.join(root, g, '製作筆記', 'p.py')
    open(note, 'w', encoding='utf-8').write("A=r'c:\\x\\GIMP-MCP\\Game X'; GP=A+r'\\用語表\\Game X_glossary.json'\nB='C:/x/GIMP-MCP/Game X/完成/卡A/a.png'\n")
    run(B, 'add', root, g, '卡A', '完成'); run(B, 'add', root, g, '卡B', '製作中')
    assert '還不能結案' in run(B, 'close', root, g) and os.path.isdir(os.path.join(root, g))
    run(B, 'set', root, g, '卡B', '完成'); run(B, 'close', root, g)
    s = open(os.path.join(root, '完成_' + g, '製作筆記', 'p.py'), encoding='utf-8').read()
    assert s.count('GIMP-MCP\\完成_Game X') == 1 and 'GIMP-MCP/完成_Game X/完成/卡A' in s and '\\Game X_glossary.json' in s, s
    assert '已結案' in run(B, 'find', root, '卡A')
    run(B, 'reopen', root, g)
    assert os.path.isdir(os.path.join(root, g)) and '完成_' not in open(os.path.join(root, g, '製作筆記', 'p.py'), encoding='utf-8').read()


@step('批次清單歸檔 archive（搬進 完成/、狀態、製作筆記路徑改到新位置）（2026-12-23 加入）')
def _():
    root = os.path.join(WD, 'proj2', 'GIMP-MCP'); g = 'Game Y'; B = os.path.join(SCR, 'batch.py')
    os.makedirs(os.path.join(root, g, '卡C', '參考')); os.makedirs(os.path.join(root, g, '製作筆記', '規則書設定'))
    open(os.path.join(root, g, '卡C', 'a.txt'), 'w').write('x')
    bj = os.path.join(root, g, '製作筆記', '規則書設定', 'b.json')
    json.dump({'pdf': 'C:/x/GIMP-MCP/Game Y/卡C/卡C.pdf', 'old': 'C:/x/GIMP-MCP/Game Y/完成/卡B/卡B.pdf', 'other': 'C:/x/GIMP-MCP/Game Y/卡CD/z.pdf'},
              open(bj, 'w', encoding='utf-8'), ensure_ascii=False)
    run(B, 'add', root, g, '卡C', '製作中')
    out = run(B, 'archive', root, g, '卡C', '--dry-run')
    assert '路徑 1 處' in out and os.path.isdir(os.path.join(root, g, '卡C')), out
    run(B, 'archive', root, g, '卡C')
    j = json.load(open(bj, encoding='utf-8'))
    assert os.path.isfile(os.path.join(root, g, '完成', '卡C', 'a.txt')) and not os.path.exists(os.path.join(root, g, '卡C'))
    assert j['pdf'] == 'C:/x/GIMP-MCP/Game Y/完成/卡C/卡C.pdf' and j['old'].endswith('完成/卡B/卡B.pdf') and j['other'].endswith('Game Y/卡CD/z.pdf'), j
    assert '完成' in run(B, 'find', root, '卡C')


@step('patchfill：隨機小塊紋理拼貼（範圍外 0 改動、不把同列圖示外框抄過來）（2026-12-23 加入）')
def _():
    from patchfill import patchfill, band_fill
    rng = np.random.default_rng(1)
    img = np.clip(rng.normal(40, 12, (300, 600, 3)), 0, 255).astype(np.uint8)          # 雜訊暗底（星空）
    cv2.putText(img, 'ABCDEFG HIJK', (60, 160), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (235, 235, 235), 4, cv2.LINE_AA)
    cv2.circle(img, (520, 148), 22, (255, 255, 255), 3)                                # 句中圖示（白色外框）
    g = img.max(2); F = np.zeros(g.shape, bool); F[115:180, 50:470] = g[115:180, 50:470] > 120
    F = cv2.dilate(F.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    icon = np.zeros(g.shape, bool); icon[120:176, 492:548] = True
    out = patchfill(img, F, (0, 0, 600, 300), F | icon, seed=3)
    d = np.abs(out.astype(int) - img).max(2) > 0
    assert not (d & ~F).any(), '範圍外有改動'
    assert out[F].max() < 160 and abs(float(out[F].mean()) - 40) < 8, (out[F].max(), out[F].mean())
    out2 = band_fill(img, F, (40, 110, 480, 185), F | icon, src_zone=(0, 200, 600, 300), seed=4)
    assert not ((np.abs(out2.astype(int) - img).max(2) > 0) & ~F).any() and out2[F].max() < 160


@step('harmonic_fill：漸層底調和內插（範圍外 0 改動、還原漸層、不滲入圖示顏色）（2026-12-27 加入）')
def _():
    from harmonic_fill import hfill
    yy, xx = np.mgrid[0:160, 0:400].astype(np.float32); base = np.stack([200 - yy * 0.3, 120 + xx * 0.1, 60 + yy * 0.2], 2)
    ref = np.clip(base + np.random.default_rng(2).normal(0, 2, base.shape), 0, 255).astype(np.uint8); img = ref.copy()
    F = np.zeros((160, 400), bool); F[50:100, 60:340] = True; img[F] = 250
    ex = np.zeros_like(F); ex[60:90, 340:370] = True; img[ex] = (0, 220, 255)            # 緊貼文字的圖示
    out = hfill(img, F, ex, (0, 0, 400, 160))
    assert not ((np.abs(out.astype(int) - img).max(2) > 0) & ~F).any(), '範圍外有改動'
    assert np.abs(out[F].astype(float) - base[F]).mean() < 5, np.abs(out[F].astype(float) - base[F]).mean()


@step('interior_angle.py text：用文字行量殘差角度（2026-12-23 加入）')
def _():
    pg = np.full((1600, 1400, 3), 255, np.uint8); card = np.full((1000, 760, 3), (60, 40, 30), np.uint8)
    for i, t in enumerate(['Use this side when', 'the Syndicate ran', 'Masterminds last turn', 'Research bid rules', 'Each player takes one']):
        cv2.putText(card, t, (60, 180 + 120 * i), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (235, 235, 235), 3, cv2.LINE_AA)
    pg[300:1300, 320:1080] = card
    M = cv2.getRotationMatrix2D((700, 800), -0.3, 1)                                  # cv2 負角＝視覺順時針 0.3°
    pg = cv2.warpAffine(pg, M, (1400, 1600), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
    d = os.path.join(WD, 'tangle'); os.makedirs(d, exist_ok=True); imwrite(os.path.join(d, 'page_1.png'), pg)
    run(os.path.join(SCR, 'interior_angle.py'), 'text', d, os.path.join(WD, 'tangle_out', 'i.json'))
    v = list(json.load(open(os.path.join(WD, 'tangle_out', 'i.json'))).values())[0]
    assert abs(v['med'] - 0.3) < 0.05, v


@step('圖示跟著字級放大：照原卡比例、扁長圖示、標題框上限、icon_check 抓得到偏小（2026-12-25 加入）')
def _():
    from zh_engine import Engine, CJK_INK, ICON_MAX
    ST = dict(rule=dict(weight='Regular', size=40, color='#111111'), label=dict(weight='Bold', size=40, color='#111111'), head=dict(weight='Bold', size=34, color='#111111'))
    IC = {'a#0': dict(file='a.png', w=36, h=36, ih=30, cap=21), 'a#1': dict(file='b.png', w=37, h=26, ih=20, cap=22), 'a#2': dict(file='c.png', w=70, h=78, ih=76, cap=30),
          'a#3': dict(file='d.png', w=36, h=36, ih=30), 'a#4': dict(file='e.png', w=40, h=20, fixed=True)}
    e = Engine(styles=ST, icons=IC); g = CJK_INK * 40
    assert abs(e.icon_size('a#0', 40)[2] - ICON_MAX * 40) < 0.1                      # 原卡 30／21＝1.43 倍 → 碰上限
    assert abs(e.icon_size('a#1', 40)[2] - 20 / 22 * g) < 0.1                        # 原卡比字矮的扁圖示：保持比例
    assert e.icon_size('a#2', 40) == (70, 78, 76) and e.icon_size('a#4', 40)[:2] == (40, 20)   # 大圖示不縮小、fixed 不動
    assert abs(e.icon_size('a#3', 40)[2] - g) < 0.1 and e.icon_size('a#0', 40, max_h=34)[2] <= 34.01
    its, _s = e.layout_block(['獲得+1{a#0}。|再獲得|{a#1}|與|{a#3}。'], 200, 260, 0, 400, 100, base_size=40, balance=False)
    sg = [s for it in its for s in it['segs'] if s['type'] == 'icon']
    assert len(sg) == 3 and all(s['w'] and s['h'] for s in sg) and all(e.width_of(it['segs']) <= 260 for it in its), its
    P = {'a': dict(page=1, items=its)}; pj, ij = os.path.join(WD, 'ic_plan.json'), os.path.join(WD, 'ic_icons.json')
    json.dump(P, open(pj, 'w', encoding='utf-8')); json.dump(IC, open(ij, 'w', encoding='utf-8'))
    assert '有問題 0 個' in run(os.path.join(SCR, 'icon_check.py'), pj, ij)
    from icon_check import check
    sg[0].update(w=36, h=36, ink=30); del sg[1]['h']                                  # 模擬：沒放大、沒寫尺寸
    fl = [r[3] for r in check(P, IC)[1]]
    assert 'SMALL' in fl and 'NOSIZE' in fl, fl
    sys.path.insert(0, TPL)
    from gen_layout import cap_height
    D = np.zeros((60, 300), bool)
    for i in range(8): D[20:41, 10 + 18 * i:20 + 18 * i] = True                       # 8 個 21px 高的字母＋一個圖示
    D[15:45, 160:190] = True
    assert cap_height(D, np.ones_like(D), [[160, 15, 30, 30]], 0) == 21



@step('圖示剪下＋銳化：黑、彩色、深底淺色在 GIMP 線性混合後都和原色相同，比直接放大清楚（2026-12-25 加入）')
def _():
    sys.path.insert(0, TPL)
    from gen_layout import cut_icon, icon_bg
    import icon_sharpen as S
    def blend(r, bg): a = r[:, :, 3:] / 255.; return S.unlin(a * S.lin(r[:, :, :3] / 255.) + (1 - a) * S.lin(np.array(bg) / 255.)) * 255
    d = os.path.join(WD, 'ic_sharp'); os.makedirs(d, exist_ok=True)
    for bg, col in (((222, 216, 222), (15, 15, 15)), ((222, 216, 222), (40, 205, 240)), ((222, 216, 222), (50, 40, 205)), ((30, 26, 28), (70, 160, 60)), ((30, 26, 28), (245, 245, 245)), ((150, 60, 40), (40, 205, 240))):
        im = np.full((46, 46, 3), bg, np.uint8); cv2.circle(im, (23, 23), 14, col, -1, cv2.LINE_AA); cv2.circle(im, (23, 23), 5, bg, -1, cv2.LINE_AA)
        im = cv2.GaussianBlur(im, (0, 0), 0.8); r = cut_icon(im, 8, 8, 30, 30); b = icon_bg(im, 8, 8, 30, 30)
        o = blend(S.sharpen(r, 54, 54, b), bg); plain = cv2.resize(im[5:41, 5:41], (54, 54), interpolation=cv2.INTER_CUBIC).astype(float)
        assert np.abs(o[27, 12] - col).max() <= 6 and np.abs(o[27, 27] - bg).max() <= 6 and np.abs(o[1, 1] - bg).max() <= 2, (bg, col, o[27, 12], o[27, 27])
        g = lambda q: np.abs(np.diff(q.mean(axis=2), axis=1)).max()
        assert g(o) > 1.1 * g(plain), (g(o), g(plain))
    imwrite(os.path.join(d, 'x.png'), r)
    seg = lambda i: dict(type='icon', id=i, file='x.png', w=54, h=54)
    P = {'a': dict(page=1, items=[dict(cx=0, cy=0, segs=[seg('a'), seg('a'), seg('f')])])}
    M = {'a': dict(bg=[150, 60, 40]), 'f': dict(fixed=True)}; assert S.run(P, d, M) == 1
    s = P['a']['items'][0]['segs']; assert s[0]['file'] == s[1]['file'] == 'sized/x_54x54.png' and s[2]['file'] == 'x.png'
    assert cv2.imdecode(np.fromfile(os.path.join(d, s[0]['file']), np.uint8), -1).shape == (54, 54, 4) and S.run(P, d, M) == 0      # 重跑不會重複處理


# ---------------------------------------------------------------- 規則書流程（有文字層的 PDF）
@step('規則書流程 01～13＋03c（假 PDF：兩段英文＋一個標題＋一個保留原文的字）')
def _():
    import pymupdf
    rd = os.path.join(WD, 'book'); wk = os.path.join(rd, 'work'); os.makedirs(os.path.join(wk, 'pages_orig'))
    pdf = os.path.join(rd, '測試規則書.pdf')
    doc = pymupdf.open(); p = doc.new_page(width=612, height=792)
    p.insert_text((72, 90), 'Game Overview', fontsize=18, fontname='hebo')
    p.insert_textbox(pymupdf.Rect(72, 120, 540, 220), 'Each player takes one turn at a time. On your turn, you may move your ship and resolve one encounter.', fontsize=10, fontname='helv')
    p.insert_textbox(pymupdf.Rect(72, 240, 540, 340), 'The game ends when a player reaches ten fame. That player wins the game.', fontsize=10, fontname='helv')
    p.insert_text((400, 500), 'Kessel', fontsize=9, fontname='helv')          # 不翻譯、保留原文的字（13 向量字要疊回它）
    doc.save(pdf)
    pix = pymupdf.open(pdf)[0].get_pixmap(matrix=pymupdf.Matrix(2480 / 612, 2480 / 612)); pix.save(os.path.join(wk, 'pages_orig', 'page_1.png'))
    cfg = json.load(open(os.path.join(RB, 'book_config_template.json'), encoding='utf-8'))
    cfg.update(name='測試規則書', pdf=pdf, workdir='work', body_pt=10.0, kmax=1.3)
    json.dump(cfg, open(os.path.join(rd, 'book.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    for s in ('01_extract_frags', '01b_spans', '02_blocks', '03_extent', '03b_annotate'):
        run(os.path.join(RB, s + '.py'), cwd=rd)
    B = json.load(open(os.path.join(wk, 'blocks_v2.json'), encoding='utf-8'))['1']
    assert len(B) >= 3, [b['en'] for b in B]
    zh = {}
    for b in B:
        if 'Overview' in b['en']: zh[b['id']] = '遊戲概要'
        elif 'turn' in b['en']: zh[b['id']] = '每位玩家輪流進行回合。輪到你時，你可以移動你的船艦，並結算一個遭遇。'
        elif 'ends' in b['en']: zh[b['id']] = '當一位玩家達到 10 點聲望時，遊戲結束，該玩家獲勝。'
    json.dump(zh, open(os.path.join(wk, 'zh_a.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    cfg['keep'] = [b['id'] for b in B if b['en'].strip() == 'Kessel']              # 保留原文的字列進 keep（04 不清、13 疊回向量字）
    assert cfg['keep'], [b['en'] for b in B]
    json.dump(cfg, open(os.path.join(rd, 'book.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    cfg['block_fix'] = {[b['id'] for b in B if 'Overview' in b['en']][0]: {'align': 'left'}}   # 03c：個別段落改屬性
    json.dump(cfg, open(os.path.join(rd, 'book.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    assert 'block_fix' in run(os.path.join(RB, '03c_post_extent.py'), cwd=rd)
    for s in ('08_zh_icons', '09_labels', '12_build_table'):
        run(os.path.join(RB, s + '.py'), cwd=rd)
    run(os.path.join(RB, '04_remove.py'), cwd=rd)
    run(os.path.join(RB, '06_damage_check.py'), cwd=rd)
    run(os.path.join(RB, '05_ghost_scan_lines.py'), cwd=rd)
    run(os.path.join(RB, '10_plan.py'), cwd=rd)
    run(os.path.join(RB, '11_preview.py'), '1', cwd=rd)
    P = json.load(open(os.path.join(wk, 'plan_v2.json'), encoding='utf-8'))
    assert len(P) == len(zh), (len(P), len(zh))
    o = imread(os.path.join(wk, 'pages_orig', 'page_1.png'), cv2.IMREAD_GRAYSCALE); r = imread(os.path.join(wk, 'pages_rm2', 'page_1.png'), cv2.IMREAD_GRAYSCALE)
    assert (o < 128).sum() > 2000 and (r < 128).sum() < 0.05 * (o < 128).sum(), '英文沒有清乾淨'
    assert os.path.exists(os.path.join(wk, 'chk', 'prev2_p1.png'))
    out = run(os.path.join(RB, '11b_overlap_check.py'), cwd=rd)
    assert '問題數 0' in out, out
    rpdf = os.path.join(rd, 'raster.pdf'); vpdf = os.path.join(rd, 'vector.pdf')     # 13：用預覽圖當成品頁，疊回保留的英文
    run(os.path.join(SCR, 'merge_pdf.py'), 'pages', rpdf, '--src-pdf', pdf, os.path.join(wk, 'chk', 'prev2_p1.png'))
    out = run(os.path.join(RB, '13_vector_keep.py'), rpdf, vpdf, '--list', cwd=rd)
    assert 'Kessel' in out and '保留範圍外的差異: 無' in out, out


@step('GIMP 端函式庫 gimp_side.py：語法檢查（實際執行要在 GIMP 裡）')
def _():
    import ast
    ast.parse(open(os.path.join(SCR, 'gimp_side.py'), encoding='utf-8').read())


print()
bad = [r for r in results if not r[1]]
print('ALL OK' if not bad else '%d 項失敗：%s' % (len(bad), [r[0] for r in bad]))
sys.exit(1 if bad else 0)
