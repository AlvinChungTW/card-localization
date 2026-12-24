"""
batch.py — 每款桌遊的「批次清單」：記錄這款桌遊有哪些檔案要中文化、各自的進度。
用來判斷新開的檔案屬於哪一款桌遊（不靠推測）。

清單位置：<專案根目錄>/<桌遊名稱>/用語表/<桌遊名稱>_批次清單.json
結案後資料夾改名為 <專案根目錄>/完成_<桌遊名稱>/（裡面的檔名不變）；本程式兩種資料夾都認得，
桌遊名稱一律是「去掉 完成_ 的名稱」。
{
  "game": "<桌遊名稱>",
  "settings": {"多個檔案": "是", "核對用語": "要核對", "製作類型": "正式"},   # 開工確認的答案，同款桌遊後續檔案沿用
  "files": [
    {"name": "角色卡_正面", "status": "製作中", "added": "2026-12-01", "note": ""}
  ]
}
status：未開始／製作中／完成

指令（<root> = 專案根目錄）：
  py batch.py find  <root> <檔名>                 這個檔名登記在哪款桌遊（檔名不含副檔名也可）
  py batch.py list  <root>                        列出所有桌遊與各檔案進度
  py batch.py add   <root> <桌遊名稱> <檔名> [狀態]   登記檔案（預設 未開始；已登記就只更新狀態）
  py batch.py set   <root> <桌遊名稱> <檔名> <狀態>   更新狀態（開工→製作中，歸檔→完成）
  py batch.py setting <root> <桌遊名稱> 鍵=值 [鍵=值…]  記錄開工確認的答案（例：核對用語=要核對 製作類型=正式）
  py batch.py archive <root> <桌遊名稱> <檔名> [--test] [--dry-run]
                                                  歸檔（第 12 步）：<桌遊>/<檔名>/ 搬進 <桌遊>/完成/（--test：專案根目錄的 測試/），
                                                  狀態設「完成」，並把 製作筆記/ 裡指向舊位置的路徑（book.json 的 pdf、程式裡的
                                                  資料夾）改到新位置。搬移失敗（檔案被開著、shell 停在裡面）時什麼都不改。
  py batch.py close <root> <桌遊名稱> [--dry-run]   結案：所有檔案都「完成」、沒有製作中的檔案資料夾時，
                                                  資料夾改名為 完成_<桌遊名稱>，並把 製作筆記/ 裡程式、設定檔
                                                  （.py .json .md .txt）寫死的舊資料夾路徑換成新名稱。
  py batch.py reopen <root> <桌遊名稱> [--dry-run]  取消結案（要再加新檔案時）：去掉 完成_，路徑一併換回。
  py batch.py match <root> <英文文字檔>             新檔案不在任何清單時用：拿卡面英文（Claude 從縮圖讀出的
                                                  卡名、關鍵詞即可）比對各桌遊用語表，算出命中幾個已確認用語，
                                                  當作詢問使用者時的推薦依據。**只是參考，一定要問使用者。**
"""
import sys, os, re, json, glob, datetime
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

STATES = ('未開始', '製作中', '完成')


KNOWN_EXT = ('.pdf', '.png', '.jpg', '.jpeg', '.tif', '.tiff', '.xcf', '.txt')


def stem(n):
    # 只去掉已知副檔名：「EUPoP-Rules-1.3-single_pages」沒有 .pdf 時，
    # splitext 會把「.3-single_pages」當副檔名（2026-12-24）
    b = os.path.basename(n)
    r, e = os.path.splitext(b)
    return r if e.lower() in KNOWN_EXT else b


DONE_PREFIX = '完成_'                     # 結案的桌遊資料夾名稱前綴（close 加上、reopen 去掉）
KEEP_DIRS = {'完成', '用語表', '製作筆記'}  # 沒有進行中的工作時，桌遊資料夾裡只會有這三個資料夾


def game_name(folder):
    return folder[len(DONE_PREFIX):] if folder.startswith(DONE_PREFIX) else folder


def game_dir(root, game):
    """桌遊資料夾的實際位置：<root>/<桌遊名稱> 或已結案的 <root>/完成_<桌遊名稱>（都沒有時回傳前者，供新建）。"""
    game = game_name(game)
    for d in (game, DONE_PREFIX + game):
        if os.path.isdir(os.path.join(root, d)):
            return os.path.join(root, d)
    return os.path.join(root, game)


def is_closed(root, game):
    return os.path.basename(game_dir(root, game)).startswith(DONE_PREFIX)


def games(root):
    """專案根目錄下，有 用語表/ 子資料夾的就是桌遊資料夾；回傳桌遊名稱（已結案的去掉 完成_）。"""
    out = []
    for d in sorted(os.listdir(root)):
        if os.path.isdir(os.path.join(root, d, '用語表')):
            out.append(game_name(d))
    return out


def path_of(root, game):
    game = game_name(game)
    return os.path.join(game_dir(root, game), '用語表', f'{game}_批次清單.json')


def load(root, game):
    p = path_of(root, game)
    if os.path.exists(p):
        return json.load(open(p, encoding='utf-8'))
    return dict(game=game, files=[])


def save(root, game, B):
    p = path_of(root, game)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(B, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def find(root, name):
    n = stem(name); hits = []
    for g in games(root):
        for f in load(root, g)['files']:
            if f['name'] == n:
                hits.append((g, f))
    if not hits:
        print(f'「{n}」不在任何桌遊的批次清單裡 → 一定要問使用者屬於哪款桌遊（可先跑 match 當推薦依據）。')
    for g, f in hits:
        print(f'「{n}」登記在：{g}（{f["status"]}）' + ('；這款桌遊已結案（資料夾 完成_' + g + '）' if is_closed(root, g) else ''))
        st = load(root, g).get('settings') or {}
        if st: print('   開工設定（沿用，不再問）：' + '、'.join(f'{k}={v}' for k, v in st.items()))
    if len(hits) > 1:
        print('注意：登記在多款桌遊，請問使用者是哪一款。')
    return hits


def list_all(root):
    gs = games(root)
    if not gs: print('還沒有任何桌遊資料夾。')
    for g in gs:
        B = load(root, g)
        print(f'■ {g}（{len(B["files"])} 個檔案）' + ('［已結案：完成_' + g + '］' if is_closed(root, g) else ''))
        for f in B['files']:
            print(f'   - {f["name"]}：{f["status"]}' + (f'（{f["note"]}）' if f.get('note') else ''))


def add(root, game, name, status='未開始'):
    assert status in STATES, status
    B = load(root, game); n = stem(name)
    for f in B['files']:
        if f['name'] == n:
            f['status'] = status; save(root, game, B); print(f'更新 {game}／{n} → {status}'); return
    B['files'].append(dict(name=n, status=status, added=datetime.date.today().isoformat(), note=''))
    save(root, game, B); print(f'登記 {game}／{n}（{status}）')
    if status != '完成' and is_closed(root, game):
        print(f'注意：{game} 已結案。要新增檔案的話先跑 reopen 取消結案，做完再 close。')


def setting(root, game, pairs):
    B = load(root, game); st = B.setdefault('settings', {})
    for kv in pairs:
        k, v = kv.split('=', 1); st[k] = v
    save(root, game, B); print('settings =', st)


def match(root, text_file):
    text = open(text_file, encoding='utf-8').read()
    res = []
    for g in games(root):
        gp = os.path.join(game_dir(root, g), '用語表', f'{g}_glossary.json')
        if not os.path.exists(gp): continue
        G = json.load(open(gp, encoding='utf-8')); hit = []
        for t in G['terms']:
            if t.get('cat') == '圖示' or t.get('status') not in ('已確認', '沿用原文'): continue
            rx = t.get('match') or (r'\b' + re.escape(t['en']) + r'\b')
            if re.search(rx, text, re.I): hit.append(t['en'])
        names = [h for h in hit if next(t for t in G['terms'] if t['en'] == h).get('cat') in ('人名', '地名', '船艦', '道具', '裝備', '物品', '陣營')]
        res.append((len(hit), g, hit, names))
    res.sort(reverse=True)
    for n, g, hit, names in res:
        print(f'{g}：命中 {n} 個已確認用語' + (f'；專有名詞：{"、".join(names[:10])}' if names else ''))
    print('（只是參考：同系列不同桌遊的人名會重疊，請一定要問使用者）')

def _fix_paths(root, notes_dir, old, new, dry):
    """把 製作筆記/ 裡寫死的「<根目錄名>/<舊資料夾>/…」換成新資料夾名稱。
    只換資料夾那一段（後面接 / \\ 或引號），用語表檔名（<桌遊名稱>_glossary.json）不動。"""
    rx = re.compile(r'(' + re.escape(os.path.basename(os.path.normpath(root))) + r'[/\\]+)' + re.escape(old) + r'(?=[/\\\'"]|$)', re.M)
    total = 0
    for dp, dn, fn in os.walk(notes_dir):
        for f in fn:
            if not f.lower().endswith(('.py', '.json', '.md', '.txt')): continue
            p = os.path.join(dp, f)
            try: s = open(p, encoding='utf-8').read()
            except UnicodeDecodeError: continue
            s2, k = rx.subn(lambda m: m.group(1) + new, s)
            if k:
                total += k; print(f'   路徑 {k} 處：{os.path.relpath(p, notes_dir)}')
                if not dry: open(p, 'w', encoding='utf-8').write(s2)
    return total


def close(root, game, dry=False):
    game = game_name(game); src = game_dir(root, game)
    if is_closed(root, game): print(f'{game} 已經結案（{os.path.basename(src)}）。'); return False
    if not os.path.isdir(src): raise SystemExit(f'找不到資料夾 {src}')
    B = load(root, game); bad = [f for f in B['files'] if f['status'] != '完成']
    extra = [d for d in os.listdir(src) if os.path.isdir(os.path.join(src, d)) and d not in KEEP_DIRS]
    if not B['files'] or bad or extra:
        print(f'{game} 還不能結案：')
        if not B['files']: print('   批次清單沒有任何檔案')
        for f in bad: print(f'   - {f["name"]}：{f["status"]}')
        for d in extra: print(f'   - 資料夾 {d}/ 還沒搬進 完成/（製作中的檔案？）')
        return False
    dst = os.path.join(root, DONE_PREFIX + game)
    if os.path.exists(dst): raise SystemExit(f'{dst} 已存在')
    print(f'結案 {game}：{len(B["files"])} 個檔案都完成' + ('（試跑，不改名）' if dry else ''))
    if dry:
        n = _fix_paths(root, os.path.join(src, '製作筆記'), game, DONE_PREFIX + game, True)
        print(f'   製作筆記內換掉的路徑共 {n} 處'); return True
    # 先改名再改路徑（2026-12-23：資料夾裡有檔案被閱讀器開著 → 改名「存取被拒」，舊版已先改了路徑，兩邊對不上）
    if not _rename(src, dst): return False
    n = _fix_paths(root, os.path.join(dst, '製作筆記'), game, DONE_PREFIX + game, False)
    print(f'   資料夾改名 → {os.path.basename(dst)}；製作筆記內換掉的路徑共 {n} 處')
    return True


def _rename(src, dst):
    try:
        os.rename(src, dst); return True
    except PermissionError:
        print(f'   ✗ 搬移／改名失敗（存取被拒）：裡面有檔案被其他程式開著（PDF 閱讀器、GIMP、編輯器），或某個 shell 的目前資料夾在它裡面（包括 Claude 自己的 Bash：先 cd 到專案根目錄再執行）。'
              f'請使用者關閉後再執行一次；路徑都沒有改。')
        return False


def archive(root, game, name, test=False, dry=False):
    """第 12 步歸檔：先搬（成功才改路徑、改狀態）。"""
    game = game_name(game); gd = game_dir(root, game); name = stem(name)
    src = os.path.join(gd, name)
    if not os.path.isdir(src): raise SystemExit(f'找不到檔案資料夾 {src}')
    dst_parent = os.path.join(root, '測試') if test else os.path.join(gd, '完成')
    dst = os.path.join(dst_parent, name)
    if os.path.exists(dst): raise SystemExit(f'{dst} 已存在（同名的舊版？先問使用者）')
    rb = re.escape(os.path.basename(os.path.normpath(root))); gb = re.escape(os.path.basename(gd)); nb = re.escape(name)
    if test:   # <root>/<桌遊>/<檔名> → <root>/測試/<檔名>
        rx = re.compile(r'(' + rb + r')([/\\]+)' + gb + r'[/\\]+' + nb + r'(?=[/\\\'"]|$)', re.M)
        rep = lambda m: m.group(1) + m.group(2) + '測試' + m.group(2) + name
    else:      # <桌遊>/<檔名> → <桌遊>/完成/<檔名>
        rx = re.compile(r'(' + gb + r')([/\\]+)' + nb + r'(?=[/\\\'"]|$)', re.M)
        rep = lambda m: m.group(1) + m.group(2) + '完成' + m.group(2) + name
    notes = os.path.join(gd, '製作筆記'); hits = []
    for dp, dn, fn in os.walk(notes):
        for f in fn:
            if not f.lower().endswith(('.py', '.json', '.md', '.txt')): continue
            p = os.path.join(dp, f)
            try: s = open(p, encoding='utf-8').read()
            except UnicodeDecodeError: continue
            s2, k = rx.subn(rep, s)
            if k: hits.append((p, s2, k))
    print(f'歸檔 {game}／{name} → {os.path.relpath(dst, root)}' + ('（試跑）' if dry else ''))
    for p, s2, k in hits: print(f'   路徑 {k} 處：{os.path.relpath(p, notes)}')
    if dry: return True
    os.makedirs(dst_parent, exist_ok=True)
    if not _rename(src, dst): return False
    for p, s2, k in hits: open(p, 'w', encoding='utf-8').write(s2)
    add(root, game, name, '完成')
    print(f'   製作筆記內改到新位置的路徑共 {sum(k for _, _, k in hits)} 處')
    return True


def reopen(root, game, dry=False):
    game = game_name(game); src = game_dir(root, game)
    if not is_closed(root, game): print(f'{game} 沒有結案，不用 reopen。'); return False
    dst = os.path.join(root, game)
    if os.path.exists(dst): raise SystemExit(f'{dst} 已存在')
    if dry:
        n = _fix_paths(root, os.path.join(src, '製作筆記'), DONE_PREFIX + game, game, True)
        print(f'   製作筆記內換回的路徑共 {n} 處'); return True
    if not _rename(src, dst): return False
    n = _fix_paths(root, os.path.join(dst, '製作筆記'), DONE_PREFIX + game, game, False)
    print(f'   資料夾改名 → {game}；製作筆記內換回的路徑共 {n} 處')
    return True


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'find': find(a[1], a[2])
    elif a[0] == 'list': list_all(a[1])
    elif a[0] == 'add': add(a[1], a[2], a[3], a[4] if len(a) > 4 else '未開始')
    elif a[0] == 'set': add(a[1], a[2], a[3], a[4])
    elif a[0] == 'match': match(a[1], a[2])
    elif a[0] == 'setting': setting(a[1], a[2], a[3:])
    elif a[0] == 'archive': archive(a[1], a[2], a[3], '--test' in a, '--dry-run' in a)
    elif a[0] == 'close': close(a[1], a[2], '--dry-run' in a)
    elif a[0] == 'reopen': reopen(a[1], a[2], '--dry-run' in a)
