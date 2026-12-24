# -*- coding: utf-8 -*-
"""
規則書流程的「每本書設定」：所有 01～12 程式都 import 這個模組。

設定檔 book.json 的位置：環境變數 BOOK_CONFIG，否則是「目前資料夾」的 book.json。
工作資料夾（pages_orig/、blocks.json、zh_*.json… 都放這裡）＝ book.json 的 workdir；相對路徑以 book.json 所在資料夾為準。
欄位說明見 book_config_template.json 與 references/rulebook.md「每本書的設定」。
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

CFG_PATH = os.path.abspath(os.environ.get('BOOK_CONFIG') or 'book.json')
if not os.path.isfile(CFG_PATH):
    raise SystemExit('找不到每本書的設定檔 %s（複製 rulebook/book_config_template.json 改成 book.json，或設定環境變數 BOOK_CONFIG）' % CFG_PATH)
CFG = json.load(open(CFG_PATH, encoding='utf-8'))
BASE = os.path.dirname(CFG_PATH)


def _abs(p):
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(BASE, p))


WD = _abs(CFG.get('workdir', '.'))


def W(*parts):
    """工作資料夾裡的路徑"""
    return os.path.join(WD, *parts)


NAME = CFG.get('name', 'rulebook')                       # 檔名（翻譯對照表、table.json 用）
PDF = _abs(CFG['pdf'])
GLOSSARY = _abs(CFG['glossary']) if CFG.get('glossary') else None
RENDER_W = CFG.get('render_width', 2480)                 # GIMP 載入 PDF 的頁寬（px）

if CFG.get('page_size_pt'):
    PW, PH = [float(v) for v in CFG['page_size_pt']]
else:                                                    # 沒寫就從 PDF 第 1 頁量
    import pymupdf as _fitz
    _r = _fitz.open(PDF)[0].rect
    PW, PH = float(_r.width), float(_r.height)
S = RENDER_W / PW                                        # PDF 點 → 像素

MIN_PT = CFG.get('min_pt', 7.5)                          # 小於此字級＝插圖裡的卡片字，保留原樣不處理
BODY_PT = CFG.get('body_pt', 10.0)                       # 內文字級（先統計各字級字數，最多的就是內文）
HEADING_FONT = CFG.get('heading_font', '')               # 標題字型名稱（部分字串）；空字串＝沒有專用標題字型
ICON_FONT = CFG.get('icon_font', 'Icon')                 # PDF 內嵌圖示字型名稱（部分字串）
ICON_NAMES = CFG.get('icon_names', {})                   # 圖示字元 unicode（hex）→ 中文名稱（翻譯標註顯示〔名稱〕）
ICON_CANON = CFG.get('icon_canon') or {v: k for k, v in ICON_NAMES.items()}   # 中文名稱 → unicode（08 核對名稱與圖示是否相符）
COLOR_NAMES = CFG.get('color_names', {'000000': 'k', 'ffffff': 'w'})          # 字色 hex → 代號 k/r/u/w
COLOUR_TAGS = CFG.get('colour_tags', {})                 # 譯文 [r]…[/r] 等代號 → 排字顏色
MARKER_COLOUR = CFG.get('marker_colour')                 # 段首條列符號、編號一律改成這個顏色（None＝照整段字色）

KEEP = set(CFG.get('keep', []))                          # 保留原圖、不清不排的段落 id（製作人員、logo 文字、索引字母…）
KEEP_NOTE = CFG.get('keep_note', {})                     # 段落 id → 對照表備註
KEEP_NOTE_PAGES = CFG.get('keep_note_pages', {})         # 頁碼 → 該頁未翻譯段落的預設備註
PROTECT = {int(k): v for k, v in CFG.get('protect', {}).items()}            # 頁碼 → [[x0,y0,x1,y1]] 清完後還原原圖
EXTRA_CLEAR = CFG.get('extra_clear', {})                 # 段落 id → [[x0,y0,x1,y1]] 額外整塊清除（句中大圖片圖示）
OBSTACLES = {int(k): v for k, v in CFG.get('obstacles', {}).items()}        # 頁碼 → [[x0,y0,x1,y1]] 排字一律避開的插圖範圍（插圖有大片平滑色塊、圓角時，自動偵測會漏掉）
MANUAL_LINE_END = {k: {int(i): x for i, x in v.items()} for k, v in CFG.get('manual_line_end', {}).items()}   # 段落 id → {行號: 行尾 x}
LABELS = CFG.get('labels', {})                           # 09 並排標籤：段落 id → [[英文, 中文], …]
LABEL_CENTER = set(CFG.get('label_center', []))          # 09 置中排的標籤段落
CAPTIONS = set(CFG.get('captions', []))                  # 插圖旁的圖說：排內文時當成障礙物
BODY_EXTRA = set(CFG.get('body_extra', []))              # 字級不是內文、但要照內文放大的段落
UNIFORM = [set(u) for u in CFG.get('uniform', [])]       # 同一組段落共用最小倍率（同一個範例列表）
KMAX = CFG.get('kmax', 1.30)                             # 內文放大倍率上限（開工設定「放大字型=不要」時設 1.0）
SIDE_FRAME = CFG.get('side_frame_px', 0)                 # 頁面左側邊框寬（px）：判斷「左側有圖示」時忽略這個範圍
IMAGE_ICONS = CFG.get('image_icons', {})                 # 句中的圖片圖示（不是圖示字型）：{名稱: {file, w, h}}，檔案放 icons2/
RELATED_PREFIX = CFG.get('related_topics_prefix')        # 「相關主題」這類清單的開頭標記（每個主題不拆開，只在「、」換行）
COLOUR_NOTE = CFG.get('colour_note', '段內換色')          # 對照表：有換色的段落加這段備註
# 02 分段規則（2026-12-22 加入；已經翻譯好的書重跑 02 前設 false，段落 id 才不會變）
HEADING_ICON_MERGE = CFG.get('heading_icon_merge', True)  # 標題同一行緊接的圖示併進標題（中文標題變短時圖示跟著標題走）
SPLIT_NUMBERED = CFG.get('split_numbered_lines', True)    # 同一左緣、連續的編號步驟（1. 2. 3.）每一步各自成段
FIRST_INDENT_SPLIT = CFG.get('first_line_indent_split', False)   # 首行縮排分段的書：連續兩行都在首行縮排位置（一行的對白、問與答）各自成段（2026-12-24 Long Live the King）


GLYPH_ICONS = CFG.get('glyph_icons', {})                 # 符號字型（頁碼方框、圓圈編號、勾號）→ 代號前綴：02 換成圖片圖示 {前綴字級_字元}，07b 從原圖剪 PNG


def glyph_prefix(name):
    return next((v for k, v in GLYPH_ICONS.items() if k in name), None)


def glyph_token(font, size, text):
    """符號字型片段 → 圖片圖示代號（字母數字照寫、其他字元寫 hex）；一個片段一個代號（頁碼方框「22」是一個框）"""
    pre = glyph_prefix(font)
    return ['{%s%d_%s}' % (pre, round(size), w if w.isascii() and w.isalnum() else ''.join('%x' % ord(c) for c in w)) for w in text.split()]


def is_icon_font(name):
    return bool(ICON_FONT) and ICON_FONT in name


def is_heading_font(name):
    return bool(HEADING_FONT) and HEADING_FONT in name
