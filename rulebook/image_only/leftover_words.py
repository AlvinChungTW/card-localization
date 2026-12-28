# usage: py leftover_words.py <書代號>：列出 OCR 讀到、清除後完全沒變的英文字（漏列的段落）；保留的圖內英文、製作人員也會出現，逐一判斷
import sys,cv2,json,importlib,re,numpy as np
sys.stdout.reconfigure(encoding='utf-8'); b=sys.argv[1]; M=importlib.import_module('c_'+b)
for p in M.P:
    O=cv2.imread(f'{b}/p{p:02d}.jpeg').astype(int); C=cv2.imread(f'{b}/clean/p{p:02d}.png').astype(int); D=np.abs(O-C).max(2)>20; o=[]
    for w in json.load(open(f'{b}/p{p:02d}_w.json',encoding='utf-8')):
        t=re.sub(r'[^A-Za-z]','',w['t'])
        if w['c']>45 and len(t)>1 and D[w['y']:w['y']+w['h'],w['x']:w['x']+w['w']].mean()<.04: o.append(f"{w['t']}@{w['x']},{w['y']}")
    print(p,len(o),' '.join(o[:45]))
