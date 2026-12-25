# -*- coding: utf-8 -*-
"""
icon_check.py — 圖示大小驗收：列出 plan 裡每個句中圖示「本體高 ÷ 中文字高」，偏小、撞到上下行的標出來。
（2026-12-25：Outer Rim 野心卡、船艦圖板的字放大了、圖示還是原尺寸，比字矮約 2 成，目視檢查漏掉）

usage: py icon_check.py <plan.json> [icons.json]
  icons.json：gen_layout.py 的輸出（或 {id: {w, h, ih, cap}}）；有 cap 時和原卡比例比，沒有就和中文字高比。
標記：
  SMALL    比應有的大小小 8% 以上（原卡比例 × 中文字高，上限 ICON_MAX × 字級；扁長圖示依寬度放寬）
  OVERLAP  圖示碰到上一行／下一行的文字範圍
  NOSIZE   plan 沒寫圖示尺寸（舊 plan 或沒用 zh_engine 排）→ 用引擎重排
結尾印「圖示 N 個，有問題 M 個」；有問題時結束代碼 1。
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zh_engine import Engine, CJK_INK


def check(plan, icons=None):
    eng = Engine(styles={}, icons=icons or {}); out = []; n = 0
    for key, pc in plan.items():
        its = pc['items']
        def size_of(it): return max([s['size'] for s in it['segs'] if s['type'] == 'text' and not s.get('overlay')] or [0])
        def span(it):
            w = sum((s.get('w', 0) + 2 * s.get('pad', 0)) if s['type'] == 'icon' else eng.tw(s['text'], s['weight'], s['size'], s.get('italic'))
                    for s in it['segs'] if not s.get('overlay'))
            x = it.get('x0', it['cx'] - w / 2); return x, x + w
        for it in its:
            sz = size_of(it); x, _ = span(it)
            for s in it['segs']:
                if s.get('overlay'): continue
                if s['type'] != 'icon':
                    x += eng.tw(s['text'], s['weight'], s['size'], s.get('italic')); continue
                n += 1; iid = s.get('id'); m = (icons or {}).get(iid, {}); flags = []
                if not s.get('h'): out.append((key, iid, None, 'NOSIZE')); continue
                xa = x + s.get('pad', 0); xb = xa + s['w']; x = xb + s.get('pad', 0)
                ink = s.get('ink') or s['h']
                if sz:
                    want = eng.icon_size(iid, sz)[2] if m else min(CJK_INK * sz, CJK_INK * sz * 1.6 * s['h'] / max(s['w'], 1))
                    if ink < 0.92 * want and not s.get('limited'): flags.append('SMALL')
                for o in its:
                    if o is it or not size_of(o) or abs(o['cy'] - it['cy']) < 0.5 * size_of(o): continue
                    a, b = span(o); half = CJK_INK * size_of(o) / 2
                    if min(b, xb) - max(a, xa) > 2 and abs(o['cy'] - it['cy']) < half + ink / 2 - 1: flags.append('OVERLAP'); break
                out.append((key, iid, round(ink / (CJK_INK * sz), 2) if sz else None, '+'.join(flags)))
    return n, out


if __name__ == '__main__':
    try: sys.stdout.reconfigure(encoding='utf-8')
    except Exception: pass
    P = json.load(open(sys.argv[1], encoding='utf-8')); IC = json.load(open(sys.argv[2], encoding='utf-8')) if len(sys.argv) > 2 else {}
    n, rows = check(P, IC); bad = [r for r in rows if r[3]]
    rs = [r[2] for r in rows if r[2]]
    if rs: print('圖示本體高 ÷ 中文字高：最小 %.2f、中位 %.2f、最大 %.2f' % (min(rs), sorted(rs)[len(rs) // 2], max(rs)))
    for r in bad: print('  ', r)
    print('圖示 %d 個，有問題 %d 個' % (n, len(bad))); sys.exit(1 if bad else 0)
