# -*- coding: utf-8 -*-
"""
zh_breaks.py — 幫中文翻譯稿自動加上斷詞點「|」（排字引擎只在 | 處換行）

為什麼要有：如果每個中文字之間都放 |，平衡換行會切出「檢定隱／匿」「失／去」「守衛／隊」這種行尾。
做法：用「詞清單」把詞綁成一個單位（最長的先比對），其他中文字之間才可換行。

用法：
    from zh_breaks import Breaker
    bk = Breaker(glossary='<桌遊>/用語表/<桌遊>_glossary.json', extra_words=['守衛隊', '這批貨'])
    s = bk.brk('如果你與所在格中的守衛隊是{X}關係，結束你的行動步驟。')
    # → '如果|你|與|所在|格|中|的|守衛隊|是|{X}關係，|結束|你|的|行動|步驟。'
    bk.check(original, s)   # 確認去掉 | 後文字逐字相同（只動斷詞點，就不必重新確認翻譯）

規則：
- 詞清單＝COMMON_WORDS（通用的規則用語、常用雙字詞）＋用語表所有中文譯法＋extra_words（這批卡的詞）。
- 含「‧」的人名整個不可拆。英文詞、英文句（含空白、連字號，如 R2-X9、Hola, amigo?）不拆。
- {圖示}＋後面的數字不拆（{credit}2,000）；數字＋量詞（1點、2張、1支，見 NUM_CLS）再綁後面一個「兩字以上」的詞（1點聲望，不綁「你」這種單字）。
- {圖示}關係 綁在一起（圖示不會落在行尾、「關係」跑到下一行）。
- 標點不放行首（逗號、句號、右括號緊貼前一個詞）；左括號、左引號緊貼後一個詞。
- [b]…[/b]、[i]…[/i] 標記不會被拆開。
改完印出每段的換行結果逐行檢查；不自然的地方把詞加進 extra_words。
"""
import json, re

OPEN = '(「『〔（《〈'          # 書名號也是（2026-12-23：「都印有《／來自無盡深淵》」把《留在行尾）
NUM_CLS = '點張個位件次格支項場種條顆艘名枚份'   # 數字後面直接接的量詞（1支巡邏隊、1項檢定、1場戰鬥）；「回」不放：會切開「1回合」
CLOSE = ')」』〕），。、：；！？…—》〉'
COMMON_WORDS = '''
如果 否則 然後 除非 並且 或者 而且 但是 因為 所以 可以 不能 必須 每個 每張 每次 每回合 任何 所有 其他 這個 這張 這些 那些 這名 該名
結束 開始 回合 行動 步驟 獲得 失去 花費 支付 檢定 通過 失敗 成功 結算 抽取 抽出 棄掉 棄置 洗入 翻面 翻轉 放置 移動 移到 移除 交換 選擇
擲骰 擲出 重擲 骰子 結果 相符 標記 卡牌 卡片 牌庫 玩家 角色 對手 目標 數值 費用 增加 減少 至少 最多 以上 以下 之後 之前 同時 立即
關係 任務 每有 所在 段落 位置 推薦 經濟 資源 標記 遊戲 規則 擴充 版本 不能 能力 效果 影響 互動 協助 交易 協商 分配 例如 因此 這種 這項 這條 一般 特殊 原始 對應 相同 不同 一起 所有 自己 其他 每位 每個 必須 仍然 無論 即使 如果 只有 直到 之後 之前 區域 空格 下一個 上一個 戰鬥 傷害 承受 恢復 獲勝 擊倒 狀態 視為 改為 下方 上方 左側 右側 進行 可能 沒有 比較 知道 什麼 我們 你們 他們 她們 自己 一點 一個 一位 一張
使用 回報 掌握 加倍 兩倍 直接 無力 資深 東西 之中 致富 有效 效率 經驗 適用 拿走 拿回 放回 放上 取得 給予 提供 生產 投入 產出 需要 例外 第二個 第三個 第一個
西元 日期 署名
'''.split()


def glossary_words(path):
    """用語表裡所有中文譯法（含「沿用原文」的英文名稱）"""
    if not path:
        return []
    terms = json.load(open(path, encoding='utf-8'))['terms']
    return [t['zh'] for t in terms if t.get('zh')]


class Breaker:
    def __init__(self, glossary=None, extra_words=(), common=True):
        words = set(extra_words) | set(glossary_words(glossary)) | (set(COMMON_WORDS) if common else set())
        words = {w for w in words if len(w) >= 2 and not re.fullmatch(r'[A-Za-z0-9 \-\'.,?!]+', w)}   # 英文由英文規則處理
        self.names = sorted({w for w in words if '‧' in w}, key=len, reverse=True)
        self.words = sorted(words - set(self.names), key=len, reverse=True)
        alts = [re.escape(n) for n in self.names] + [
            r'\[/?[bih]\]', r'\[c=#[0-9a-fA-F]{6}\]', r'\[/c\]',
            r'\{[\w\-#]+\}[\d,+]*',                                  # {圖示}＋數字
            r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+',                       # 型號、代號：R2-X9、T-800
            r'[+\-]?\d[\d,]*[' + NUM_CLS + ']?',                         # 數字（＋量詞）
            r"[A-Za-z][A-Za-z0-9\-' ?!.,]*[A-Za-z0-9?!.]",           # 英文詞、英文句
            r'\s+'] + [re.escape(w) for w in self.words] + ['.']
        self.rx = re.compile('|'.join(alts))

    def brk(self, s):
        units = []
        for t in self.rx.findall(s):
            if re.fullmatch(r'\[/?[bih]\]|\[c=#[0-9a-fA-F]{6}\]|\[/c\]', t):
                if t.startswith('[/') and units: units[-1] += t
                else: units.append(t)
                continue
            if units and (t[0] in CLOSE or units[-1][-1:] in OPEN or re.fullmatch(r'\[[bih]\]|\[c=#[0-9a-fA-F]{6}\]', units[-1])
                          or t.isspace() or (re.search(r'\d[' + NUM_CLS + ']$', units[-1]) and len(t) >= 2 and not t.isspace())
                          or (units[-1].endswith('}') and t == '關係')
                          or (re.search(r'\d\s*$', units[-1]) and t[0] in NUM_CLS + '人輪回')):   # 「需要 2 點」：數字＋空格＋量詞不拆開（2026-12-22）
                units[-1] += t
            else:
                units.append(t)
        out = '|'.join(units)
        return re.sub(r'(\[[bih]\]|\[c=#[0-9a-fA-F]{6}\])\|', r'\1', out)

    @staticmethod
    def check(original, broken):
        """去掉 | 後必須和原文逐字相同"""
        if original.replace('|', '') != broken.replace('|', ''):
            raise ValueError('斷詞後文字改變了：%r → %r' % (original, broken))
        return True


if __name__ == '__main__':
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    bk = Breaker(glossary=sys.argv[1] if len(sys.argv) > 1 else None)
    for s in ['如果你與所在格中的守衛是{X}關係，結束你的行動步驟。否則，結算下方與擲骰結果相符的段落。',
              '你可以花費{c4#0}3,000以獲得下方的角色，並棄掉 R2-X9 的標記。你每有1張任務，此費用減少{c4#1}1,000。',
              '[i]「Hola, amigo?」他從陰影中走出來問道。[/i]']:
        b = bk.brk(s); Breaker.check(s, b); print(b)
